from datetime import datetime, timedelta, timezone
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('image_retention', BASE/'infra/release/image_retention.py')
retention = importlib.util.module_from_spec(spec)
spec.loader.exec_module(retention)


class RetentionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.now = datetime(2026, 12, 8, 12, tzinfo=timezone.utc)
        self.images = {}
        self.calls = []
        self.fail_delete = set()
        self.late_references = set()
        self.before_delete = None
        self.before_reinspect = None
        self.inspections = {}
        current, previous = self.image(1), self.image(2)
        self.current = self.release(current)
        (self.root/'release.json').write_text(json.dumps(self.current))
        (self.root/'previous-release.json').write_text(json.dumps(self.release(previous)))
        (self.root/'release.env').write_text('APP_IMAGE='+self.current['image']+'\n')
        self.live = [{'Id':'api', 'Image':current['Id'], 'State':{'Running':True,'Health':{'Status':'healthy'}},
            'Config':{'Labels':{
                'com.docker.compose.project':'resume-studio', 'com.docker.compose.service':'api',
                'org.opencontainers.image.revision':self.current['backend'],
                'com.docker.compose.project.environment_file':str(self.root/'release.env'),
                'com.docker.compose.project.working_dir':str(self.root/'releases'/self.current['backend']/'infra/release'),
                'com.docker.compose.project.config_files':','.join([
                    str(self.root/'releases'/self.current['backend']/'infra/release/compose.yaml'),
                    str(self.root/'releases'/self.current['frontend']/'deploy/compose.frontend.yaml'),
                    str(self.root/'releases'/self.current['frontend']/'deploy/compose.behind-panel.yaml')])}}}]

    def tearDown(self):
        self.temporary.cleanup()

    def image(self, number, age=48):
        revision = f'{number:040x}'
        compose = self.root/'releases'/revision/'infra/release/compose.yaml'
        compose.parent.mkdir(parents=True, exist_ok=True)
        compose.write_text('name: resume-studio\nservices: {}\n')
        image = {'Id':f'sha256:{number:064x}',
                 'RepoDigests':[retention.REPOSITORY+f'@sha256:{number+1000:064x}'],
                 'RepoTags':[], 'Created':(self.now-timedelta(hours=age)).isoformat(),
                 'Config':{'Labels':{'org.opencontainers.image.revision':revision}}}
        self.images[image['Id']] = image
        return image

    def release(self, image):
        return {'backend':image['Config']['Labels']['org.opencontainers.image.revision'],
                'frontend':'f'*40,'image':image['RepoDigests'][0]}

    def runner(self, args):
        self.calls.append(args)
        if args[:2] == ['image','inspect']:
            values = []
            for ref in args[2:]:
                if self.inspections.get(ref, 0) and self.before_reinspect:
                    self.before_reinspect(ref)
                self.inspections[ref] = self.inspections.get(ref, 0) + 1
                found = [image for image in self.images.values() if ref == image['Id'] or ref in image['RepoDigests'] or ref in image['RepoTags']]
                if len(found) != 1:
                    raise retention.RetentionError('Image missing')
                values.extend(found)
            return json.dumps(values).encode()
        if args[:2] == ['ps','-aq']:
            if len(args) > 2:
                image = args[-1].removeprefix('ancestor=')
                if image in self.late_references:
                    return b'late-container\n'
                return '\n'.join(c['Id'] for c in self.live if c['Image']==image).encode()
            return '\n'.join(c['Id'] for c in self.live).encode()
        if args[0] == 'inspect':
            return json.dumps(self.live).encode()
        if args[:2] == ['image','ls']:
            ids = '\n'.join(self.images).encode()
            if self.before_delete:
                self.before_delete()
            return ids
        if args[:2] == ['image','rm']:
            self.assertEqual(len(args), 3)
            if args[2] in self.fail_delete:
                raise retention.RetentionError('Removal refused')
            del self.images[args[2]]
            return b''
        raise AssertionError('Unexpected Docker operation: '+repr(args))

    def prune(self, apply=True):
        return retention.prune(self.root, runner=self.runner, now=self.now, apply=apply)

    def removals(self):
        return [c for c in self.calls if c[:2]==['image','rm']]

    def test_dry_run_and_age_boundary_keep_current_previous(self):
        old = self.image(3, 24)
        self.image(4, 23.99)
        report = self.prune(apply=False)
        self.assertEqual(report['candidates'], [old['Id']])
        self.assertEqual(report['removed'], [])
        self.assertEqual(self.removals(), [])
        self.assertEqual(self.prune()['removed'], [old['Id']])
        self.assertEqual(self.removals(), [['image','rm',old['Id']]])

    def test_staged_and_all_running_or_stopped_container_images_are_protected(self):
        staged = self.image(3)
        record = self.release(staged)
        del record['frontend']
        (self.root/'staged-backend.json').write_text(json.dumps(record))
        for number, running in [(4,False),(5,True)]:
            image = self.image(number)
            self.live.append({'Id':str(number),'Image':image['Id'],'State':{'Running':running},
                              'Config':{'Labels':{'com.docker.compose.project':'another-project'}}})
        self.assertEqual(self.prune()['candidates'], [])
        self.assertEqual(self.removals(), [])

    def test_unknown_shared_foreign_or_unverifiable_images_are_not_owned(self):
        self.image(3)['RepoTags'] = ['ghcr.io/another/project:shared']
        self.image(4)['RepoDigests'] = []
        self.image(5)['RepoDigests'] = ['ghcr.io/mingan-x/resume-studio-backend-other@sha256:'+'5'*64]
        self.image(6)['Config']['Labels'] = {}
        self.image(7)['Config']['Labels']['org.opencontainers.image.revision'] = '../foreign'
        image = self.image(8)
        (self.root/'releases'/self.release(image)['backend']/'infra/release/compose.yaml').write_text('name: unrelated\n')
        self.assertEqual(self.prune()['candidates'], [])
        self.assertEqual(self.removals(), [])

    def test_missing_previous_and_malformed_staging_abort_before_deletion(self):
        self.image(3)
        previous = self.root/'previous-release.json'
        original = previous.read_bytes()
        previous.unlink()
        with self.assertRaises(retention.RetentionError):
            self.prune()
        previous.write_bytes(original)
        (self.root/'staged-backend.json').write_text('{"image":"untrusted"}')
        with self.assertRaises(retention.RetentionError):
            self.prune()
        self.assertEqual(self.removals(), [])

    def test_incomplete_pull_and_protected_revision_mismatch_abort(self):
        staged = self.image(3)
        value = self.release(staged)
        del value['frontend']
        (self.root/'staged-backend.json').write_text(json.dumps(value))
        del self.images[staged['Id']]
        with self.assertRaises(retention.RetentionError):
            self.prune()
        (self.root/'staged-backend.json').unlink()
        self.images[f'sha256:{1:064x}']['Config']['Labels']['org.opencontainers.image.revision'] = 'a'*40
        with self.assertRaises(retention.RetentionError):
            self.prune()
        self.assertEqual(self.removals(), [])

    def test_project_labels_actual_image_health_and_configuration_are_checked(self):
        self.image(3)
        original = json.dumps(self.live)
        for change in [lambda: self.live[0].update(Image=f'sha256:{99:064x}'),
                       lambda: self.live[0]['Config']['Labels'].update({'com.docker.compose.project':'foreign'}),
                       lambda: self.live[0]['Config']['Labels'].update({'com.docker.compose.project.config_files':'/other/compose.yaml'}),
                       lambda: self.live[0]['State']['Health'].update(Status='unhealthy')]:
            self.live = json.loads(original)
            change()
            with self.assertRaises(retention.RetentionError):
                self.prune()
        self.live = json.loads(original)
        (self.root/'release.env').write_text('APP_IMAGE=unexpected\n')
        with self.assertRaises(retention.RetentionError):
            self.prune()
        self.assertEqual(self.removals(), [])

    def test_container_reference_created_after_selection_is_rechecked(self):
        old = self.image(3)
        self.late_references.add(old['Id'])
        report = self.prune()
        self.assertEqual(report['candidates'], [old['Id']])
        self.assertEqual(report['skipped'], [old['Id']])
        self.assertEqual(self.removals(), [])

    def test_changed_release_metadata_does_not_delete_selected_images(self):
        old = self.image(3)
        self.before_delete = lambda: (self.root/'previous-release.json').write_text(json.dumps(self.release(old)))
        report = self.prune()
        self.assertEqual(report['failed'], [old['Id']])
        self.assertEqual(self.removals(), [])

    def test_new_foreign_tag_is_rechecked_immediately_before_removal(self):
        old = self.image(3)
        def add_foreign_tag(ref):
            if ref == old['Id']:
                old['RepoTags'].append('ghcr.io/another/project:retained')
        self.before_reinspect = add_foreign_tag
        report = self.prune()
        self.assertEqual(report['candidates'], [old['Id']])
        self.assertEqual(report['skipped'], [old['Id']])
        self.assertEqual(self.removals(), [])

    def test_frontend_only_release_can_keep_existing_api_container_labels(self):
        self.image(3)
        self.live[0]['Config']['Labels']['com.docker.compose.project.config_files'] = ','.join([
            str(self.root/'releases'/self.current['backend']/'infra/release/compose.yaml'),
            str(self.root/'releases'/('e'*40)/'deploy/compose.frontend.yaml'),
            str(self.root/'releases'/('e'*40)/'deploy/compose.behind-panel.yaml')])
        self.assertEqual(len(self.prune()['removed']), 1)

    def test_failed_nonforced_removal_is_reported_without_rolling_back_other_cleanup(self):
        failed, removed = self.image(3), self.image(4)
        self.fail_delete.add(failed['Id'])
        report = self.prune()
        self.assertEqual(report['failed'], [failed['Id']])
        self.assertEqual(report['removed'], [removed['Id']])
        self.assertIn(failed['Id'], self.images)
        self.assertTrue(all(c[:2]==['image','rm'] and len(c)==3 for c in self.removals()))

    def test_metadata_read_symlinks_are_rejected(self):
        with patch.object(Path, 'is_symlink', return_value=True):
            with self.assertRaises(retention.RetentionError):
                self.prune()
        self.assertEqual(self.removals(), [])

    def test_malformed_age_aborts_and_future_images_are_kept(self):
        image = self.image(3, -1)
        self.assertEqual(self.prune()['candidates'], [])
        image['Created'] = 'not-a-date'
        with self.assertRaises(retention.RetentionError):
            self.prune()
        self.assertEqual(self.removals(), [])

    def test_cleanup_has_a_per_release_removal_limit(self):
        for number in range(3, 25):
            self.image(number)
        report = self.prune()
        self.assertEqual(len(report['candidates']), 22)
        self.assertEqual(len(report['removed']), retention.MAX_REMOVALS)


if __name__ == '__main__':
    unittest.main()

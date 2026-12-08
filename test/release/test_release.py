import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[2]


def load(name, relative):
    spec = importlib.util.spec_from_file_location(name, BASE/relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cd = load('release_cd', 'infra/release/cd.py')
manage = load('release_manage', 'infra/release/manage.py')


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)

    def tearDown(self):
        self.temporary.cleanup()

    def archive(self, names, kind=tarfile.REGTYPE):
        path = self.root/'test.tar'
        with tarfile.open(path, 'w') as archive:
            for name in names:
                info = tarfile.TarInfo(name)
                info.type = kind
                if kind == tarfile.REGTYPE:
                    info.size = 2
                    archive.addfile(info, io.BytesIO(b'ok'))
                else:
                    info.linkname = '/etc/passwd'
                    archive.addfile(info)
        return path

    def test_artifact_paths_links_and_duplicates_are_rejected(self):
        for names, kind in [(['../escape'], tarfile.REGTYPE),
                            (['/etc/passwd'], tarfile.REGTYPE),
                            (['dist/link'], tarfile.SYMTYPE),
                            (['dist/link'], tarfile.LNKTYPE),
                            (['dist/index.html', 'dist/index.html'], tarfile.REGTYPE),
                            (['deploy/compose.yaml'], tarfile.REGTYPE)]:
            with self.subTest(names=names, kind=kind):
                with tempfile.TemporaryDirectory() as destination:
                    with self.assertRaises(ValueError):
                        cd.extract(self.archive(names, kind), Path(destination), 'dist')

    def test_frontend_extraction_preserves_bytes_and_requires_index(self):
        archive = self.archive(['dist/index.html', 'dist/assets/app.js'])
        web = self.root/'web'
        web.mkdir()
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
        with patch.object(cd, 'WEB', web):
            cd.stage_frontend('a'*40, archive, digest)
            self.assertEqual((web/('a'*40)/'dist/assets/app.js').read_bytes(), b'ok')
            cd.stage_frontend('a'*40, archive, digest)
            with self.assertRaises(ValueError):
                cd.stage_frontend('a'*40, archive, '0'*64)
            archive = self.archive(['dist/assets/app.js'])
            with self.assertRaises(ValueError):
                cd.stage_frontend('b'*40, archive, '1'*64)

    def test_artifact_size_limit(self):
        with patch.object(cd, 'MAX_BYTES', 1):
            with self.assertRaises(ValueError):
                cd.extract(self.archive(['dist/index.html']), self.root/'target', 'dist')

    def test_header_checksum_component_and_identity_validation(self):
        data = b'asset'
        header = {'sha': 'a'*40, 'archiveSha256': hashlib.sha256(data).hexdigest()}
        destination = self.root/'payload'
        stream = lambda value: io.BytesIO(json.dumps(value).encode()+b'\n'+data)
        self.assertEqual(cd.request(stream(header), 'frontend', destination), header)
        for changed in [{**header, 'sha': 'main'}, {**header, 'archiveSha256': '0'*64},
                        {**header, 'unexpected': 'secret'}]:
            with self.assertRaises(ValueError):
                cd.request(stream(changed), 'frontend', destination)
        with self.assertRaises(ValueError):
            cd.request(io.BytesIO(b'x'*16385), 'frontend', destination)

    def test_migration_guard_rejects_added_modified_and_deleted_migrations(self):
        old = self.root/'old'
        new = self.root/'new'
        for root in [old, new]:
            folder = root/'prisma/migrations/001'
            folder.mkdir(parents=True)
            (folder/'migration.sql').write_text('CREATE TABLE example(id int);')
        cd.guard_migrations(old, new)
        sql = new/'prisma/migrations/001/migration.sql'
        (old/'prisma/migrations/001/migration.sql').write_bytes(b'CREATE TABLE example(id int);\r\n')
        sql.write_bytes(b'CREATE TABLE example(id int);\n')
        cd.guard_migrations(old, new)
        sql.write_text('DROP TABLE example;')
        with self.assertRaises(ValueError):
            cd.guard_migrations(old, new)
        sql.write_bytes(b'CREATE TABLE example(id int);\n')
        extra = new/'prisma/migrations/002/migration.sql'
        extra.parent.mkdir()
        extra.write_text('ALTER TABLE example ADD COLUMN value text;')
        with self.assertRaises(ValueError):
            cd.guard_migrations(old, new)
        extra.unlink()
        sql.unlink()
        with self.assertRaises(ValueError):
            cd.guard_migrations(old, new)

    def test_stale_branch_is_rejected_before_staging(self):
        with patch.object(cd, 'ROOT', self.root), patch.object(cd, 'run'), \
             patch.object(cd.subprocess, 'check_output', return_value='b'*40+'\n'):
            with self.assertRaises(ValueError):
                cd.stage_source('backend', 'a'*40, self.root)
        self.assertFalse((self.root/'releases'/('a'*40)).exists())

    def test_failed_activation_restores_previous_release_without_advancing_record(self):
        old = {'backend': 'a'*40, 'frontend': 'b'*40, 'image': 'old'}
        new = {**old, 'frontend': 'c'*40}
        (self.root/'release.json').write_text(json.dumps(old))
        with patch.object(manage, 'ROOT', self.root), patch.object(manage, 'validate'), \
             patch.object(manage, 'start', side_effect=[RuntimeError('health failed'), None]) as start, \
             patch.object(manage, 'cleanup_images') as cleanup:
            with self.assertRaises(RuntimeError):
                manage.activate(new)
            self.assertEqual([call.args[0] for call in start.call_args_list], [new, old])
            cleanup.assert_not_called()
        self.assertEqual(json.loads((self.root/'release.json').read_text()), old)
        self.assertFalse((self.root/'previous-release.json').exists())

    def test_successful_activation_preserves_previous_and_same_release_is_idempotent(self):
        old = {'backend': 'a'*40, 'frontend': 'b'*40, 'image': 'old'}
        new = {**old, 'frontend': 'c'*40}
        (self.root/'release.json').write_text(json.dumps(old))
        with patch.object(manage, 'ROOT', self.root), patch.object(manage, 'validate'), \
             patch.object(manage, 'start') as start, patch.object(manage, 'health') as health, \
             patch.object(manage, 'cleanup_images') as cleanup:
            manage.activate(new)
            manage.activate(new)
            self.assertEqual(start.call_count, 1)
            health.assert_called_once_with(new)
            self.assertEqual(cleanup.call_count, 2)
        self.assertEqual(json.loads((self.root/'release.json').read_text()), new)
        self.assertEqual(json.loads((self.root/'previous-release.json').read_text()), old)

    def test_cleanup_failure_cannot_change_committed_release(self):
        old = {'backend':'a'*40,'frontend':'b'*40,'image':'old'}
        new = {**old,'frontend':'c'*40}
        (self.root/'release.json').write_text(json.dumps(old))
        (self.root/'image_retention.py').write_text('def prune(*args, **kwargs):\n    raise RuntimeError("unavailable")\n')
        with patch.object(manage, 'ROOT', self.root), patch.object(manage, 'validate'), \
             patch.object(manage, 'start') as start, patch('builtins.print') as output:
            manage.activate(new)
        self.assertEqual(start.call_count, 1)
        self.assertEqual(json.loads((self.root/'release.json').read_text()), new)
        self.assertEqual(json.loads((self.root/'previous-release.json').read_text()), old)
        self.assertTrue(any('cleanup skipped' in str(call) for call in output.call_args_list))

    def test_backend_staging_identity_is_saved_before_pull_without_credentials(self):
        old = {'backend':'a'*40,'frontend':'b'*40,'image':'old'}
        (self.root/'release.json').write_text(json.dumps(old))
        candidate = {'sha':'c'*40,'archiveSha256':hashlib.sha256(b'').hexdigest(),
                     'image':'ghcr.io/mingan-x/resume-studio-backend@sha256:'+'d'*64,
                     'registryUsername':'fixture','registryToken':'fixture-secret'}
        manager = SimpleNamespace(release_lock=nullcontext,
                                  atomic=lambda path,content:path.write_text(content))
        def failed_pull(*args):
            receipt = json.loads((self.root/'staged-backend.json').read_text())
            self.assertEqual(receipt, {'backend':candidate['sha'],'image':candidate['image']})
            raise RuntimeError('pull failed')
        with patch.object(cd, 'ROOT', self.root), patch.object(cd, 'manager', return_value=manager), \
             patch.object(cd, 'stage_source', return_value=self.root/'source'), \
             patch.object(cd, 'guard_migrations'), patch.object(cd, 'pull_image', side_effect=failed_pull):
            with self.assertRaises(RuntimeError):
                cd.deploy('backend', io.BytesIO(json.dumps(candidate).encode()+b'\n'))
        self.assertEqual(json.loads((self.root/'release.json').read_text()), old)

    def test_health_requires_frontend_hash_and_expected_host(self):
        class Response(io.BytesIO):
            status = 200
        requested = []
        def response(request, **kwargs):
            url = request.full_url if hasattr(request, 'full_url') else request
            requested.append(request)
            return Response(b'{"status":"ok"}' if url.endswith('/health') else b'index' if url.endswith('/') else b'{}')
        with patch.object(Path, 'read_bytes', return_value=b'index'), \
             patch.object(manage.urllib.request, 'urlopen', side_effect=response):
            manage.health({'frontend':'b'*40})
        self.assertEqual(requested[1].get_header('Host'), 'resume.minganx.top')
        self.assertEqual(requested[2].get_header('Host'), 'resume.minganx.top')
        with patch.object(Path, 'read_bytes', return_value=b'different'), \
             patch.object(manage.urllib.request, 'urlopen', side_effect=response), \
             patch.object(manage.time, 'monotonic', side_effect=[0,0,91]), \
             patch.object(manage.time, 'sleep'):
            with self.assertRaises(RuntimeError):
                manage.health({'frontend':'b'*40})


if __name__ == '__main__':
    unittest.main()

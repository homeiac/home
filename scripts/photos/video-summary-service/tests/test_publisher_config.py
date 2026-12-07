"""Exercise the actual init template with libpq, not only Python/INI parsing."""
import os
from pathlib import Path
import tempfile
import textwrap
import unittest
from unittest.mock import patch
import psycopg


class PublisherConfigTests(unittest.TestCase):
    def test_coverage_init_only_keeps_reader_configuration(self):
        manifest=Path(__file__).resolve().parents[4]/'gitops/clusters/homelab/apps/video-summary/coverage.yaml'
        text=manifest.read_text();start=text.index('              import configparser,io');end=text.index('          securityContext:',start)
        code=textwrap.dedent(text[start:end])
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            for name in ('reader','private'):
                (root/name).mkdir();code=code.replace('/'+name,str(root/name))
            config='[photo_pipeline]\nhost=127.0.0.1\nport=1\ndbname=fixture\nuser=video_summary_reader\n'
            config+='[immich_reader]\nhost=127.0.0.1\nport=1\ndbname=fixture\nuser=video_summary_reader\n'
            config+='[query_library]\nuser=video_summary_librarian\n'
            (root/'reader/pg_service.conf').write_text(config)
            (root/'reader/pgpass').write_text('127.0.0.1:1:fixture:video_summary_reader:synthetic-reader\n'
                '127.0.0.1:1:fixture:video_summary_librarian:synthetic-writer\n')
            exec(compile(code,'coverage-init','exec'),{})
            self.assertNotIn('query_library',(root/'private/pg_service.conf').read_text())
            self.assertNotIn('synthetic-writer',(root/'private/pgpass').read_text())
            self.assertEqual((root/'private/pgpass').stat().st_mode&0o777,0o600)
            (root/'reader/pg_service.conf').write_text(config.replace('video_summary_reader','video_summary_librarian'))
            with self.assertRaisesRegex(ValueError,'coverage_requires_reader_role'):
                exec(compile(code,'coverage-init','exec'),{})

    def test_native_libpq_parses_scoped_services_and_excludes_unneeded_credentials(self):
        manifest=Path(__file__).resolve().parents[4]/'gitops/clusters/homelab/apps/video-summary/publisher.yaml'
        text=manifest.read_text();start=text.index('                  import configparser,io');end=text.index('              securityContext:',start)
        code=textwrap.dedent(text[start:end])
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            for name in ('reader','writer','private'):
                (root/name).mkdir();code=code.replace('/'+name,str(root/name))
            def service(name,user):
                return f'[{name}]\nhost=127.0.0.1\nport=1\ndbname=fixture\nuser={user}\nsslmode=disable\n'
            (root/'reader/pg_service.conf').write_text(service('photo_pipeline','video_summary_reader')+
                service('immich_reader','video_summary_reader')+service('query_library','video_summary_librarian'))
            (root/'reader/pgpass').write_text('127.0.0.1:1:fixture:video_summary_reader:synthetic-reader\n'+
                '127.0.0.1:1:fixture:video_summary_librarian:synthetic-librarian\n')
            (root/'writer/pg_service.conf').write_text(service('summary_publisher','video_summary_composer'))
            (root/'writer/pgpass').write_text('127.0.0.1:1:fixture:video_summary_composer:synthetic-composer\n')
            exec(compile(code,'publisher-init','exec'),{})
            config=(root/'private/pg_service.conf').read_text()
            self.assertNotIn('query_library',config)
            self.assertNotIn('synthetic-librarian',(root/'private/pgpass').read_text())
            self.assertEqual((root/'private/pgpass').stat().st_mode&0o777,0o600)
            with patch.dict(os.environ,{'PGSERVICEFILE':str(root/'private/pg_service.conf'),'PGPASSFILE':str(root/'private/pgpass')}):
                for name in ('photo_pipeline','immich_reader','summary_publisher'):
                    # Closed localhost port proves libpq parsed the real generated
                    # file without needing a database or real credentials.
                    with self.subTest(service=name),self.assertRaises(psycopg.OperationalError) as error:
                        psycopg.connect(service=name,connect_timeout=1)
                    self.assertNotIn('syntax error',str(error.exception))
                    self.assertIn('127.0.0.1',str(error.exception))


if __name__=='__main__':unittest.main()

"""Validate reviewed covering DDL against PostgreSQL's actual index definitions."""
import os
from pathlib import Path
import re
import unittest
import psycopg
from provision_read_indexes import matches_definition


@unittest.skipUnless(os.environ.get('PHOTO_ACTION_TEST_DSN'),'PostgreSQL fixture DSN required')
class CoveringIndexes(unittest.TestCase):
    def test_native_definitions_are_verified_without_changing_rows(self):
        with psycopg.connect(os.environ['PHOTO_ACTION_TEST_DSN']) as db:
            try:
                db.execute('''CREATE TABLE public.asset_face("ownerId" uuid,"assetId" uuid,id uuid,"personGroupId" uuid,
                    "boundingBoxX1" int,"boundingBoxY1" int,"boundingBoxX2" int,"boundingBoxY2" int,
                    "imageWidth" int,"imageHeight" int,"deletedAt" timestamptz,"isVisible" bool);
                  CREATE TABLE public.asset_exif("assetId" uuid,"fileSizeInByte" bigint);
                  CREATE TABLE public.asset("ownerId" uuid,"libraryId" uuid,type text,id uuid,checksum bytea,
                    "originalFileName" text,"fileCreatedAt" timestamptz,"fileModifiedAt" timestamptz,
                    "deletedAt" timestamptz,"isOffline" bool,visibility text)''')
                raw=(Path(__file__).resolve().parents[1]/'kubernetes/photo-action-read-indexes.sql').read_text()
                for statement in re.sub(r'--[^\n]*','',raw).split(';'):
                    statement=statement.strip()
                    if not statement:continue
                    db.execute(statement.replace(' CONCURRENTLY',''))
                    name=statement.split()[6]
                    definition=db.execute('SELECT pg_get_indexdef(%s::regclass)',(name,)).fetchone()[0]
                    if isinstance(definition,bytes):definition=definition.decode()
                    self.assertTrue(matches_definition(statement,definition),definition)
            finally:db.rollback()

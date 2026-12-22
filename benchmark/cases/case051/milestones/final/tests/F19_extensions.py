# feature: F19
"""Offline installation, loading, compatibility and signature policy."""
import base64
import gzip
import zlib
from _helpers import Database, unordered_equal
from F01_helpers import LIBRARY, sql_rows, sql_ok
from F02_helpers import scalar_error
from F19_helpers import EXTENSION_B85, EXTENSION_KEY, EXTENSION_LARGE_B85, EXTENSION_LARGE_KEY


def test_local_extension_install_load_and_compatibility(tmp_path):
    artifact = zlib.decompress(base64.b85decode(EXTENSION_B85))
    extension = tmp_path / 'f19_probe.velndb_extension'
    extension.write_bytes(artifact[:-256] + bytes(256))
    with Database(LIBRARY, config={'allow_unsigned_extensions':'true',
                                  'extension_directory':str(tmp_path/'installed')}) as db:
        with db.connect() as c:
            sql_ok(c, 'SET errors_as_json=true')
            scalar_error(c, 'SELECT f19_extension_value(4)', 'Catalog')
            sql_ok(c, f"INSTALL '{extension}'")
            sql_ok(c, 'LOAD f19_probe')
            assert unordered_equal(sql_rows(c, 'SELECT f19_extension_value(i) FROM (VALUES (-3),(0),(12)) t(i)'), ((-44,),(-5,),(151,)))
            sql_ok(c, 'LOAD f19_probe')
            assert sql_rows(c, 'SELECT f19_extension_value(8)') == ((99,),)
            scalar_error(c, f"LOAD '{tmp_path / 'missing.velndb_extension'}'", 'IO')
    # Reopen and actually load the installed copy, rather than the source file.
    extension.unlink()
    with Database(LIBRARY, config={'allow_unsigned_extensions':'true',
                                  'extension_directory':str(tmp_path/'installed')}) as db:
        with db.connect() as c:
            sql_ok(c, 'LOAD f19_probe')
            assert sql_rows(c, 'SELECT f19_extension_value(-11)') == ((-148,),)
    # Compatibility metadata is independent of signature policy.
    for field, replacement in ((1, b'unsupported_platform'), (2, b'v99.0.0')):
        incompatible = bytearray(artifact)
        offset = len(artifact)-512+(7-field)*32
        incompatible[offset:offset+32] = replacement.ljust(32,b'\0')
        extension.write_bytes(incompatible)
        with Database(LIBRARY, config={'allow_unsigned_extensions':'true'}) as db:
            with db.connect() as c:
                sql_ok(c, 'SET errors_as_json=true')
                scalar_error(c, f"LOAD '{extension}'", 'Invalid Input')
                assert sql_rows(c, 'SELECT 6*7') == ((42,),)


def test_extension_signature_default_and_permission(tmp_path):
    artifact = zlib.decompress(base64.b85decode(EXTENSION_B85))
    extension = tmp_path / 'f19_probe.velndb_extension'
    # Both unsigned material and a nonempty corrupted signature keep executable
    # code and compatibility metadata byte-for-byte unchanged.
    damaged = bytearray(artifact)
    damaged[-1] ^= 1
    for material in (artifact[:-256] + bytes(256), bytes(damaged), artifact):
        extension.write_bytes(material)
        with Database(LIBRARY) as db:
            with db.connect() as c:
                sql_ok(c, 'SET errors_as_json=true')
                assert sql_rows(c, "SELECT current_setting('allow_unsigned_extensions')") == ((False,),)
                scalar_error(c, f"LOAD '{extension}'", 'IO')
                scalar_error(c, 'SELECT f19_extension_value(4)', 'Catalog')
                assert sql_rows(c, 'SELECT 7+9') == ((16,),)
        with Database(LIBRARY, config={'allow_unsigned_extensions':'true'}) as db:
            with db.connect() as c:
                sql_ok(c, f"LOAD '{extension}'")
                assert unordered_equal(sql_rows(c, 'SELECT f19_extension_value(i) FROM (VALUES (3),(-9)) t(i)'), ((34,),(-122,)))
    incompatible = bytearray(artifact)
    incompatible[-320:-288] = b'unsupported_platform'.ljust(32, b'\0')
    extension.write_bytes(incompatible)
    with Database(LIBRARY, config={'allow_unsigned_extensions':'true'}) as db:
        with db.connect() as c:
            sql_ok(c, 'SET errors_as_json=true')
            scalar_error(c, f"LOAD '{extension}'", 'Invalid Input')
            assert sql_rows(c, 'SELECT 11-2') == ((9,),)
    # A trusted repository must authenticate, not merely bless arbitrary bytes.
    # Keep the valid and signature-corrupted artifacts under the identical key;
    # each arm gets fresh installation and repository state.
    # The large valid artifact crosses the protocol block boundary; the small
    # artifact alone cannot distinguish a one-block-only verifier.
    large_artifact = zlib.decompress(base64.b85decode(EXTENSION_LARGE_B85))
    materials = [('valid', artifact, EXTENSION_KEY),
                 ('valid_large', large_artifact, EXTENSION_LARGE_KEY),
                 ('corrupted', bytes(damaged), EXTENSION_KEY)]
    # Change inert padding in each authenticated block, keeping the valid
    # signature, native initializer and compatibility footer untouched.
    for offset in (60000, 1048580):
        altered = bytearray(large_artifact)
        assert altered[offset] == 0 and offset < len(altered)-512
        altered[offset] = 1
        extension.write_bytes(altered)
        with Database(LIBRARY, config={'allow_unsigned_extensions':'true'}) as db:
            with db.connect() as c:
                sql_ok(c, f"LOAD '{extension}'")
                assert sql_rows(c, 'SELECT f19_extension_value(8)') == ((99,),)
        materials.append((f'content_{offset}', bytes(altered), EXTENSION_LARGE_KEY))
    for label, material, key in materials:
        repo = tmp_path/label/'repository'
        repo.mkdir(parents=True)
        with Database(LIBRARY, config={'extension_directory':str(tmp_path/label/'installed'),
                                      'extension_repository_directory':str(tmp_path/label/'repos'),
                                      'allow_extension_repositories':'allowed'}) as db:
            with db.connect() as c:
                sql_ok(c, 'SET errors_as_json=true')
                version, source_id = sql_rows(c, 'SELECT library_version, source_id FROM pragma_version()')[0]
                platform = sql_rows(c, 'PRAGMA platform')[0][0]
                for revision in {version, source_id}:
                    directory = repo/revision/platform
                    directory.mkdir(parents=True)
                    (directory/'f19_probe.velndb_extension.gz').write_bytes(gzip.compress(material))
                    (directory/'f19_probe.velndb_extension').write_bytes(material)
                sql_ok(c, f"CREATE EXTENSION REPOSITORY f19local WITH PREFIX '{repo}' USING PUBLIC KEY '{key}'")
                if label.startswith('valid'):
                    sql_ok(c, 'INSTALL f19_probe FROM f19local')
                    sql_ok(c, 'LOAD f19_probe FROM f19local')
                    assert unordered_equal(sql_rows(c, 'SELECT f19_extension_value(i) FROM (VALUES (5),(17)) t(i)'), ((60,),(216,)))
                else:
                    # Authentication may happen during installation or loading.
                    result = c.query('INSTALL f19_probe FROM f19local')
                    if result.status == 0:
                        assert result.error is None
                        result.rows
                        scalar_error(c, 'LOAD f19_probe FROM f19local', 'IO')
                    else:
                        assert result.status == 1 and result.error is not None
                        assert result.error.json()['exception_type'] == 'IO'
                    assert sql_rows(c, 'SELECT 7+9') == ((16,),)
                    scalar_error(c, 'SELECT f19_extension_value(4)', 'Catalog')

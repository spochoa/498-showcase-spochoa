"""The workspace's upload namespace belongs to users, including dotfiles."""
import io
import os
from pathlib import Path
import tempfile
import unittest

from agent import workspace_helper as workspace


@unittest.skipUnless(hasattr(os, 'setxattr'), 'Workspace helper runs in the Linux agent container')
class WorkspaceCleanupTests(unittest.TestCase):
    def test_cleanup_preserves_user_names_and_removes_only_marked_partials(self):
        with tempfile.TemporaryDirectory() as folder:
            root = os.open(folder, workspace.DIRECTORY_FLAGS)
            try:
                user_name = '.upload-' + 'a' * 32 + '.tmp'
                workspace.write_file(root, user_name, io.BytesIO(b'user notes'), 10)
                nested = Path(folder) / 'nested'
                nested.mkdir()
                partial = nested / '.upload-interrupted.tmp'
                partial.write_bytes(b'incomplete')
                os.setxattr(partial, workspace.UPLOAD_MARKER, workspace.UPLOAD_MARKER_VALUE)
                link = Path(folder) / 'symlink'
                link.symlink_to(nested, target_is_directory=True)
                workspace.cleanup_stale_uploads(root)
                self.assertEqual((Path(folder) / user_name).read_bytes(), b'user notes')
                self.assertFalse(partial.exists())
                self.assertTrue(link.is_symlink())
                workspace.cleanup_stale_uploads(root)
                self.assertTrue((Path(folder) / user_name).exists())
            finally:
                os.close(root)

    def test_failed_upload_removes_its_marked_partial(self):
        with tempfile.TemporaryDirectory() as folder:
            root = os.open(folder, workspace.DIRECTORY_FLAGS)
            try:
                with self.assertRaises(ValueError):
                    workspace.write_file(root, 'file.txt', io.BytesIO(b'short'), 20)
                self.assertEqual(os.listdir(folder), [])
            finally:
                os.close(root)

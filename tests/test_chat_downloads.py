"""Download metadata must reconstruct from durable turns without unsafe paths."""
import unittest
from types import SimpleNamespace as NS

from backend.codex import messages_from_thread


def item(name, **fields):
    return NS(root=type(name, (), fields)())


class ChatDownloadTests(unittest.TestCase):
    def test_final_reply_gets_changed_paths_on_every_history_read(self):
        def change(path, kind='add', move_path=None):
            return NS(path=path, kind=NS(root=NS(type=kind, move_path=move_path)))

        thread = NS(thread=NS(turns=[NS(status=NS(value='completed'), items=[
            item('AgentMessageThreadItem', text='Working'),
            item('FileChangeThreadItem', changes=[
                change('/workspace/notes.txt'), change('./notes.txt'),
                change('old.txt', 'update', '/workspace/new.txt'),
                change('deleted.txt', 'delete'), change('/etc/passwd'),
                change('../secret'), change('a/../secret'), change('a\\b'),
            ]),
            item('AgentMessageThreadItem', text='Done'),
        ])]))
        expected = [dict(role='assistant', text='Working'),
                    dict(role='assistant', text='Done', finished=True,
                         changed_files=['new.txt', 'notes.txt'])]
        self.assertEqual(messages_from_thread(thread), expected)
        self.assertEqual(messages_from_thread(thread), expected)

    def test_running_reply_has_no_download_metadata(self):
        thread = NS(thread=NS(turns=[NS(status='inProgress', items=[
            item('AgentMessageThreadItem', text='Still writing'),
        ])]))
        self.assertEqual(messages_from_thread(thread), [dict(role='assistant', text='Still writing')])

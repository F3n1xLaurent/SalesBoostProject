import importlib.util
import gzip
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

spec=importlib.util.spec_from_file_location('prod_log_reader',Path(__file__).with_name('prod-log-reader.py'))
reader=importlib.util.module_from_spec(spec);spec.loader.exec_module(reader)
UUID='3252dc10-7e97-4997-b3a3-e6f702e9de51'


class RestrictedLogTests(unittest.TestCase):
    def test_only_named_log_and_known_containers_are_accessible(self):
        args=reader.command_args('pipecat-log '+UUID)
        self.assertEqual(args[:5],['exec','-i','salesboost-pipecat-1','python','-I'])
        self.assertEqual(args[-1],UUID)
        self.assertEqual(reader.command_args('logs-tail app 120'),['logs','--tail','120','salesboost-app-1'])
        self.assertEqual(reader.command_args('health')[-1],'salesboost-pipecat-1')

    def test_shell_file_transfer_forwarding_and_injection_are_denied(self):
        for command in ('','bash','sh -c id','cat /etc/shadow','scp -f /etc/passwd','internal-sftp',
                'pipecat-log ../../etc/shadow','pipecat-log '+UUID+';id',
                'pipecat-log '+UUID+' extra','logs-tail other 10','logs-tail app 501',
                'logs-tail app --follow','logs-tail app -1','health; id'):
            with self.subTest(command=command),self.assertRaises(ValueError):reader.command_args(command)

    def test_denied_commands_never_invoke_docker(self):
        with patch.dict(reader.os.environ,{'SSH_ORIGINAL_COMMAND':'bash'}),patch.object(reader.subprocess,'run') as run:
            self.assertEqual(reader.main(),2);run.assert_not_called()

    def test_log_reader_exports_one_file_and_rejects_symlinks_and_large_files(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/(UUID+'.jsonl')
            env={**os.environ,'PIPECAT_LOG_DIR':directory}
            def read():return subprocess.run([sys.executable,'-I','-c',reader.READER,UUID],env=env,capture_output=True)
            payload=b'{"event":"test"}\n';path.write_bytes(payload)
            result=read();self.assertEqual(result.returncode,0)
            self.assertEqual(gzip.decompress(result.stdout),payload)
            path.unlink();path.symlink_to(Path(directory)/'different-file')
            self.assertNotEqual(read().returncode,0)
            path.unlink()
            with path.open('wb') as stream:stream.truncate(64*1024*1024+1)
            self.assertNotEqual(read().returncode,0)


if __name__=='__main__':unittest.main()

import sys
import unittest
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import drive_library as lib


class RetentionTests(unittest.TestCase):
    def test_whole_series_uses_latest_activity(self):
        rows = [dict(id='old episode',group='series',since=1),
                dict(id='movie',group='movie',since=2),
                dict(id='recent episode',group='series',since=3)]
        result = lib.retention(rows)
        self.assertEqual([age for age,_ in result],[2,3])
        self.assertEqual(len(result[1][1]),2)

    def test_pressure_releases_oldest_verified_copy_until_reserve_recovers(self):
        import tempfile
        import time
        with tempfile.TemporaryDirectory() as temp, ExitStack() as changes:
            def sub(name, **kwargs):
                return changes.enter_context(patch.object(lib,name,**kwargs))
            sub('BASE',new=Path(temp))
            sub('configured',return_value=True)
            sub('idle',return_value=True)
            sub('reconcile')
            sub('backup')
            now = time.time()
            rows = [dict(id=key,group=key,rec={},local=True,cloud=cloud,since=now-age*lib.DAY)
                    for key,age,cloud in [('recent',1,True),('old',80,True),('unbacked',89,False)]]
            sub('inventory',return_value=rows)
            release=sub('release')
            changes.enter_context(patch.object(lib.shutil,'disk_usage',side_effect=[
                SimpleNamespace(free=n) for n in [0,0,lib.RESERVE,lib.RESERVE]]))
            lib.cycle()
            release.assert_called_once_with(rows[1],automatic=True)

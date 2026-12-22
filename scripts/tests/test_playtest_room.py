"""Persistence/ownership regressions. Synthetic histories live ONLY in temp files.

No socket, game, AP check, item grant or qualification is produced by this suite.
With --config, the existing real AP classes/seed are used for save round trips.
"""
import argparse
import asyncio
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import pickle
import sys
import tempfile
import unittest
from unittest.mock import patch
import zlib

REPO=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location('room',REPO/'scripts/archipelago_playtest_room.py')
room=importlib.util.module_from_spec(spec);spec.loader.exec_module(room)
CONFIG=None

class LocalContracts(unittest.TestCase):
    def test_owner_is_scoped_and_releases(self):
        with tempfile.TemporaryDirectory() as temp:
            a=Path(temp)/'one';b=Path(temp)/'two'
            with room.profile_owner(a):
                self.assertTrue(room.busy(a));self.assertFalse(room.busy(b))
            self.assertFalse(room.busy(a))
    def test_actual_permission_error_is_not_reported_as_owner(self):
        with patch.object(Path,'open',side_effect=PermissionError('denied')):
            with self.assertRaises(PermissionError):room.busy(Path(tempfile.gettempdir()))
    def test_atomic_failure_keeps_previous_file(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'save';path.write_bytes(b'original')
            with patch.object(room.os,'replace',side_effect=PermissionError('denied')) as replace:
                with self.assertRaises(PermissionError):room.atomic_bytes(path,b'complete candidate')
                self.assertEqual(replace.call_count,1)
            self.assertEqual(path.read_bytes(),b'original')
            self.assertEqual(next(path.parent.glob('save.tmp.*')).read_bytes(),b'complete candidate')

class RealAPSaveContracts(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if CONFIG is None:raise unittest.SkipTest('Supply --config for existing AP save contracts')
        cls.cfg,cls.case=room.configuration(CONFIG)
        cls.core=room.load_core(cls.cfg,cls.case)
    def context(self):
        import worlds
        from worlds.AutoWorld import AutoWorldRegister
        worlds.network_data_package={'games':{n:c.get_data_package_data() for n,c in AutoWorldRegister.world_types.items()}}
        ctx=room.durable_context(self.core,self.cfg['seedSha256'])(
            '127.0.0.1',38281,None,None,1,10,False)
        ctx.load(str(self.case/self.cfg['seedArchive']),False)
        return ctx
    def synthetic(self,ctx):
        from NetUtils import NetworkItem
        # Offline-only ordering/ownership fixture. This never reaches the real
        # room/profile or bridge and is not evidence of received gameplay items.
        ctx.received_items[(0,1,True)]=[NetworkItem(270100007,270040102,1,2),NetworkItem(270100402,270000004,1,2)]
        ctx.location_checks[(0,1)]={270040102,270000004}
        ctx.client_game_state[(0,1)]=30
    def test_real_ap_history_and_completion_round_trip(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'Room.apsave';ctx=self.context();self.synthetic(ctx)
            ctx.save_filename=str(path);ctx.saving=True
            self.assertTrue(ctx.save())  # Immediate, before a queued acknowledgment.
            encoded=self.core.restricted_loads(zlib.decompress(path.read_bytes()))
            self.assertEqual(encoded[room.SAVE_PIN],self.cfg['seedSha256'])
            restored=self.context()
            room.restore(restored,path,self.cfg['seedSha256'],'',self.core.restricted_loads)
            self.assertEqual(restored.received_items,ctx.received_items)
            self.assertEqual(restored.location_checks,ctx.location_checks)
            self.assertEqual(restored.client_game_state,ctx.client_game_state)
    def test_missing_corrupt_and_wrong_seed_are_not_reset(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'Room.apsave';ctx=self.context()
            with self.assertRaises(FileNotFoundError):room.restore(ctx,path,'expected','',self.core.restricted_loads)
            for raw in (b'interrupted write',zlib.compress(pickle.dumps({room.SAVE_PIN:'wrong'}))):
                path.write_bytes(raw)
                with self.assertRaises(Exception):room.restore(ctx,path,'expected','',self.core.restricted_loads)
                self.assertEqual(path.read_bytes(),raw)
    def test_legacy_save_requires_exact_reviewed_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'Room.apsave';ctx=self.context()
            raw=zlib.compress(pickle.dumps(ctx.get_save()));path.write_bytes(raw)
            with self.assertRaises(ValueError):room.restore(ctx,path,self.cfg['seedSha256'],'unknown',self.core.restricted_loads)
            room.restore(ctx,path,self.cfg['seedSha256'],hashlib.sha256(raw).hexdigest(),self.core.restricted_loads)
    def test_denied_save_never_retries_or_sends_ack(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'Room.apsave';ctx=self.context();ctx.save_filename=str(path);ctx.saving=True
            self.assertTrue(ctx.save());before=path.read_bytes();self.synthetic(ctx)
            with patch.object(room.os,'replace',side_effect=PermissionError('synthetic denial')) as replace:
                self.assertFalse(ctx.save());self.assertFalse(ctx.save())
                self.assertEqual(replace.call_count,1)
            self.assertEqual(path.read_bytes(),before)
            # The failed-save branch must return before any await/transport.
            # Advance only that coroutine; a Windows event loop is unnecessary.
            blocked=ctx.send_msgs(None,[{'cmd':'RoomUpdate'}])
            try:
                with self.assertRaises(StopIteration) as stopped:blocked.send(None)
                self.assertFalse(stopped.exception.value)
            finally:blocked.close()

if __name__=='__main__':
    p=argparse.ArgumentParser(add_help=False);p.add_argument('--config',type=Path)
    args,remaining=p.parse_known_args();CONFIG=args.config
    unittest.main(argv=[sys.argv[0],*remaining])

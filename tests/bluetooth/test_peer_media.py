"""Pure tests for the narrow extension of native audio ownership."""
import pytest


BT = ("bluez_input.test", None)
SS = ("sendspin:fixture", None)
CALL = ("phone-in", "phone-out")


def test_latest_play_wins_only_after_native_release(isolated):
    m = isolated.load("bluetooth.mode")
    bt = m.request_peer_playback("bluetooth", 1)
    with m.claim(BT, peer=bt):
        assert m.peer_current(bt)
        ss = m.request_peer_playback("sendspin", 1)
        assert not m.peer_current(bt)
        assert m.pending_peer() is None
        with pytest.raises(RuntimeError):
            with m.claim(SS, peer=ss):
                pass
        assert m.request_peer_playback("bluetooth", 1) is None
    assert m.pending_peer() == ss
    with m.claim(SS, peer=ss):
        assert m.peer_current(ss)
        assert not m.cancel_peer(bt)
        new_bt = m.request_peer_playback("bluetooth", 2)
        assert not m.peer_current(ss)
    assert m.pending_peer() == new_bt
    with pytest.raises(m.MediaDismissed):
        with m.claim(SS, peer=ss):
            pass
    with m.claim(BT, peer=new_bt):
        assert m.peer_current(new_bt)
    assert m.pending_peer() is None


def test_call_clears_pending_and_blocks_media_events(isolated):
    m = isolated.load("bluetooth.mode")
    ss = m.request_peer_playback("sendspin", 1)
    with m.claim(CALL):
        assert m.request_peer_playback("sendspin", 2) is None
        assert m.request_peer_playback("bluetooth", 1) is None
        assert m.pending_peer() is None
    assert m.pending_peer() is None
    assert m.request_peer_playback("sendspin", 2) is None
    with pytest.raises(m.MediaDismissed):
        with m.claim(SS, peer=ss):
            pass
    assert m.request_peer_playback("sendspin", 3)


def test_cancel_and_failed_native_claim_cleanup(isolated):
    m = isolated.load("bluetooth.mode")
    ss = m.request_peer_playback("sendspin", 1)
    assert m.cancel_peer(ss)
    assert not m.cancel_peer(ss)
    assert m.request_peer_playback("sendspin", 1) is None
    ss = m.request_peer_playback("sendspin", 2)
    with pytest.raises(OSError):
        with m.claim(SS, peer=ss):
            raise OSError("synthetic output failure")
    assert not m.active() and m.pending_peer() is None
    assert not m.peer_current(ss)


def test_native_claim_unchanged_without_peer(isolated):
    m = isolated.load("bluetooth.mode")
    with m.claim(BT) as running:
        running()
        assert m.snapshot()[:2] == (m.RUNNING, BT)
    assert not m.active()

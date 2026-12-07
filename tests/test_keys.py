from inference_monitor.keys import decode_all


def test_single_keys_and_arrows():
    assert decode_all("m") == ["m"]
    assert decode_all("\x1b[A") == ["up"]
    assert decode_all("\x1b") == ["esc"]
    assert decode_all("\r") == ["enter"]


def test_several_keys_in_one_read():
    assert decode_all("2\r") == ["2", "enter"]
    assert decode_all("\x1b[B\x1b[Bq") == ["down", "down", "q"]

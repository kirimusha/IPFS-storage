import io
import wave
import pytest
from uploader.audio import create_wav


def test_wav_contains_original_pcm():
    pcm = b"\x00\x00\xff\x7f" * 100
    with wave.open(io.BytesIO(create_wav(pcm, 16000)), "rb") as wav:
        assert wav.getnchannels() == 1
        assert wav.getsampwidth() == 2
        assert wav.getframerate() == 16000
        assert wav.readframes(wav.getnframes()) == pcm


@pytest.mark.parametrize("pcm,rate", [(b"",16000),(b"x",16000),(b"xx",0)])
def test_invalid_audio(pcm, rate):
    with pytest.raises(ValueError):
        create_wav(pcm, rate)

"""Создание настоящего WAV из 16-битного моно PCM, присланного браузером."""
import io
import wave


def create_wav(pcm, sample_rate):
    if not pcm or len(pcm) % 2:
        raise ValueError("Нужны непустые 16-битные PCM-данные")
    if not 8000 <= sample_rate <= 192000:
        raise ValueError("Некорректная частота записи")
    result = io.BytesIO()
    with wave.open(result, "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(sample_rate)
        audio.writeframes(pcm)
    return result.getvalue()

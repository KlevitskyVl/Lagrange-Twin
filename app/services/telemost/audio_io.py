import asyncio
import queue

import numpy as np
import sounddevice as sd


class AudioIO:
    def __init__(self, sample_rate: int, input_device: str, output_device: str):
        self.sample_rate = sample_rate
        self.input_device = self._find_device(input_device, input=True)
        self.output_device = self._find_device(output_device, input=False)
        self.input_queue: asyncio.Queue[bytes] = asyncio.Queue(maxsize=40)
        self.output_queue: queue.Queue[bytes] = queue.Queue(maxsize=100)
        self._out_buf = bytearray()
        self.loop = None
        self.in_stream = None
        self.out_stream = None

    @staticmethod
    def _find_device(fragment: str, input: bool):
        devices = sd.query_devices()
        for idx, d in enumerate(devices):
            channels = d["max_input_channels"] if input else d["max_output_channels"]
            if channels > 0 and fragment.lower() in d["name"].lower():
                return idx
        kind = "входное" if input else "выходное"
        raise RuntimeError(
            f"Не найдено {kind} аудиоустройство с фрагментом имени '{fragment}'. "
            "Запусти python -m app.services.telemost.list_audio_devices"
        )

    def start(self):
        self.loop = asyncio.get_running_loop()

        def input_callback(indata, frames, time_info, status):
            if status:
                print("Audio input:", status)
            data = (np.clip(indata[:, 0], -1, 1) * 32767).astype(np.int16).tobytes()

            def put():
                if not self.input_queue.full():
                    self.input_queue.put_nowait(data)

            if self.loop and not self.loop.is_closed():
                self.loop.call_soon_threadsafe(put)

        def output_callback(outdata, frames, time_info, status):
            needed = frames * 2
            while len(self._out_buf) < needed:
                try:
                    self._out_buf.extend(self.output_queue.get_nowait())
                except queue.Empty:
                    break

            if len(self._out_buf) >= needed:
                chunk = bytes(self._out_buf[:needed])
                del self._out_buf[:needed]
            else:
                chunk = bytes(self._out_buf) + b"\x00" * (needed - len(self._out_buf))
                self._out_buf.clear()

            samples = np.frombuffer(chunk, dtype=np.int16)
            outdata[:, 0] = samples.astype(np.float32) / 32768.0

        self.in_stream = sd.InputStream(
            device=self.input_device,
            samplerate=self.sample_rate,
            channels=1,
            dtype="float32",
            blocksize=1200,
            callback=input_callback,
        )
        self.out_stream = sd.OutputStream(
            device=self.output_device,
            samplerate=self.sample_rate,
            channels=1,
            dtype="float32",
            blocksize=1200,
            callback=output_callback,
        )
        self.in_stream.start()
        self.out_stream.start()

    async def read(self) -> bytes:
        return await self.input_queue.get()

    def write(self, pcm: bytes):
        try:
            self.output_queue.put_nowait(pcm)
        except queue.Full:
            print("Предупреждение: очередь воспроизведения переполнена")

    def close(self):
        for attr in ("in_stream", "out_stream"):
            stream = getattr(self, attr)
            if stream:
                try:
                    stream.stop()
                    stream.close()
                finally:
                    setattr(self, attr, None)
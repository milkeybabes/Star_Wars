"""Single-file OpenDML AVI writer, uncompressed 24-bit bottom-up DIB.

Based on the Marble Madness RawAvi writer. RIFF/AVIX segments and their
indexes live inside one file; no external parts, codecs or dependencies.
"""
import struct
from fractions import Fraction
from pathlib import Path

FPS = 60
SIZE = (640, 480)
# Internal RIFF size, not a file-size limit. Keep below the 1 GiB boundary.
LIMIT = 1_000_000_000
SUPER_CAPACITY = 8192  # > 8 TB at the normal RIFF size


class RawAvi:
    def __init__(self, path, width, height, fps=59.922743):
        self.base, self.w, self.h = str(path), width, height
        if not (0 < width <= 32767 and 0 < height <= 32767 and fps > 0):
            raise ValueError('Invalid AVI dimensions or frame rate')
        r = Fraction(fps).limit_denominator(1_000_000)
        self.rate, self.scale = r.numerator, r.denominator
        self.stride = (width * 3 + 3) & ~3
        self.frame_size = self.stride * height
        self.frames_total = 0
        self.segments = []
        self.f = open(self.base, 'xb')
        self._start_riff(first=True)

    @staticmethod
    def _chunk(tag, data):
        return tag + struct.pack('<I', len(data)) + data + (b'\0' if len(data) & 1 else b'')

    def _patch(self, pos, data):
        end = self.f.tell()
        self.f.seek(pos)
        self.f.write(data)
        self.f.seek(end)

    def _u32(self, pos, value):
        self._patch(pos, struct.pack('<I', value))

    def _start_riff(self, first=False):
        f = self.f
        self.riff_at = f.tell()
        f.write(b'RIFF\0\0\0\0' + (b'AVI ' if first else b'AVIX'))
        self.first = first
        self.index = []
        self.frames = 0
        if first:
            size = self.frame_size
            usec = round(1_000_000 * self.scale / self.rate)
            avih = struct.pack('<14I', usec, min(0xffffffff, size * self.rate // self.scale), 0, 0x10,
                               0, 0, 1, size, self.w, self.h, 0, 0, 0, 0)
            strh = struct.pack('<4s4sIHHIIIIIIIIhhhh', b'vids', b'DIB ', 0, 0, 0, 0,
                               self.scale, self.rate, 0, 0, size, 0xffffffff, 0, 0, 0, self.w, self.h)
            strf = struct.pack('<IiiHHIIiiII', 40, self.w, self.h, 1, 24, 0, size, 0, 0, 0, 0)
            # AVI_INDEX_OF_INDEXES: 64-bit locations of each ix00 chunk.
            indx = struct.pack('<HBBI4sIII', 4, 0, 0, 0, b'00db', 0, 0, 0) + bytes(16 * SUPER_CAPACITY)
            strl = b'strl' + self._chunk(b'strh', strh) + self._chunk(b'strf', strf) + self._chunk(b'indx', indx)
            odml = b'odml' + self._chunk(b'dmlh', bytes(248))
            hdrl = b'hdrl' + self._chunk(b'avih', avih) + self._chunk(b'LIST', strl) + self._chunk(b'LIST', odml)
            header = self._chunk(b'LIST', hdrl)
            base = f.tell()
            self.avih_at = base + header.index(b'avih') + 8
            self.strh_at = base + header.index(b'strh') + 8
            self.indx_at = base + header.index(b'indx') + 8
            self.dmlh_at = base + header.index(b'dmlh') + 8
            f.write(header)
        self.movi_at = f.tell()
        f.write(b'LIST\0\0\0\0movi')

    def add(self, rgb):
        if self.f.closed:
            raise ValueError('AVI is closed')
        if len(rgb) != self.w * self.h * 3:
            raise ValueError('Incorrect RGB frame size')
        # Include index overhead before starting a new *internal* RIFF.
        n = self.frames + 1
        overhead = 32 + 8*n + (8 + 16*n if self.first else 0)
        if self.frames and self.f.tell() - self.riff_at + 8 + self.frame_size + overhead > LIMIT:
            if len(self.segments) + 1 >= SUPER_CAPACITY:
                raise OverflowError('OpenDML superindex capacity exhausted')
            self._finish_riff()
            self._start_riff()
        row = self.w * 3
        pad = b'\0' * (self.stride - row)
        out = bytearray()
        for y in range(self.h - 1, -1, -1):
            line = bytearray(rgb[y*row:(y+1)*row])
            line[0::3], line[2::3] = line[2::3], line[0::3]
            out += line + pad
        self._add_dib(out)

    def _add_dib(self, out):
        # Absolute positions are retained as Python integers (not 32-bit).
        self.index.append(self.f.tell())
        self.f.write(b'00db' + struct.pack('<I', self.frame_size))
        self.f.write(out)
        self.frames += 1
        self.frames_total += 1

    def _finish_riff(self):
        f = self.f
        # Standard index entries point to frame payload, not the chunk header.
        base = self.movi_at + 8
        ix = struct.pack('<HBBI4sQI', 2, 0, 1, self.frames, b'00db', base, 0)
        ix += b''.join(struct.pack('<II', p + 8 - base, self.frame_size) for p in self.index)
        ix_at = f.tell()
        chunk = self._chunk(b'ix00', ix)
        f.write(chunk)
        self.segments.append((ix_at, len(chunk), self.frames))
        end_movi = f.tell()
        if self.first:
            # Legacy index for readers restricted to the first RIFF.
            legacy = b''.join(struct.pack('<4sIII', b'00db', 0x10, p-base, self.frame_size) for p in self.index)
            f.write(self._chunk(b'idx1', legacy))
            self._u32(self.avih_at + 16, self.frames)
        self._u32(self.movi_at + 4, end_movi - self.movi_at - 8)
        self._u32(self.riff_at + 4, f.tell() - self.riff_at - 8)

    def close(self):
        if not self.f.closed:
            try:
                self._finish_riff()
                self._u32(self.strh_at + 32, self.frames_total)
                self._u32(self.dmlh_at, self.frames_total)
                self._u32(self.indx_at + 4, len(self.segments))
                self._patch(self.indx_at + 24, b''.join(struct.pack('<QII', *s) for s in self.segments))
            finally:
                self.f.close()


class AviWriter(RawAvi):
    def __init__(self, path, size=SIZE, fps=FPS):
        self.path = Path(path)
        super().__init__(path, *size, fps=fps)

    def write(self, rgb):
        self.add(rgb)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

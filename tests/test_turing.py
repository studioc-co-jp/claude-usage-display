import unittest
from unittest import mock

from PIL import Image, ImageDraw

from claude_usage_display.turing import (
    FULL_FRAME_EVERY,
    Command,
    Orientation,
    IncompleteWrite,
    TuringRevA,
    UsbTransport,
    brightness_level,
    changed_regions,
    encode_command,
    encode_orientation,
    location_id,
    to_rgb565le,
)


class FakeTransport:
    def __init__(self):
        self.writes: list[bytes] = []
        self.closed = False

    def write(self, data: bytes) -> None:
        self.writes.append(bytes(data))

    def close(self) -> None:
        self.closed = True


class EncodeTest(unittest.TestCase):
    def test_full_screen_bitmap_header_landscape(self):
        # x=0, y=0, ex=479, ey=319 を 10 ビットずつ詰める
        self.assertEqual(encode_command(Command.DISPLAY_BITMAP, 0, 0, 479, 319), bytes((0, 0, 7, 125, 63, 197)))

    def test_full_screen_bitmap_header_portrait(self):
        self.assertEqual(encode_command(Command.DISPLAY_BITMAP, 0, 0, 319, 479), bytes((0, 0, 4, 253, 223, 197)))

    def test_coordinates_round_trip(self):
        for x, y, ex, ey in ((1, 2, 3, 4), (1023, 1023, 1023, 1023), (5, 600, 700, 9)):
            b = encode_command(Command.CLEAR, x, y, ex, ey)
            self.assertEqual((b[0] << 2) | (b[1] >> 6), x)
            self.assertEqual(((b[1] & 63) << 4) | (b[2] >> 4), y)
            self.assertEqual(((b[2] & 15) << 6) | (b[3] >> 2), ex)
            self.assertEqual(((b[3] & 3) << 8) | b[4], ey)

    def test_coordinate_out_of_range(self):
        with self.assertRaises(ValueError):
            encode_command(Command.CLEAR, 1024)

    def test_orientation_is_11_bytes(self):
        self.assertEqual(encode_orientation(Orientation.LANDSCAPE), bytes((0, 0, 0, 0, 0, 121, 102, 1, 224, 1, 64)))
        self.assertEqual(encode_orientation(Orientation.REVERSE_LANDSCAPE)[6], 103)
        self.assertEqual(encode_orientation(Orientation.PORTRAIT)[7:], bytes((1, 64, 1, 224)))

    def test_brightness(self):
        self.assertEqual(brightness_level(100), 0)
        self.assertEqual(brightness_level(0), 255)
        self.assertEqual(brightness_level(30), 178)
        with self.assertRaises(ValueError):
            brightness_level(101)

    def test_rgb565_little_endian(self):
        image = Image.new("RGB", (4, 1))
        image.putpixel((0, 0), (255, 0, 0))
        image.putpixel((1, 0), (0, 255, 0))
        image.putpixel((2, 0), (0, 0, 255))
        image.putpixel((3, 0), (255, 255, 255))
        self.assertEqual(to_rgb565le(image), bytes.fromhex("00f8" "e007" "1f00" "ffff"))


class TuringRevATest(unittest.TestCase):
    def setUp(self):
        self.transport = FakeTransport()
        self.display = TuringRevA(self.transport)

    def test_frame_is_header_then_64_aligned_chunks(self):
        self.display.show(Image.new("RGB", (480, 320), (10, 20, 30)))
        header, *chunks = self.transport.writes
        self.assertEqual(header, encode_command(Command.DISPLAY_BITMAP, 0, 0, 479, 319))
        self.assertEqual(sum(map(len, chunks)), 480 * 320 * 2)
        self.assertTrue(all(len(c) % 64 == 0 for c in chunks))

    def test_initialize_resyncs_then_sets_orientation_and_turns_the_screen_on(self):
        self.display.initialize(brightness=30)
        writes = self.transport.writes
        self.assertEqual(writes[0], encode_command(Command.DISPLAY_BITMAP, 0, 0, 319, 479))
        self.assertEqual(sum(map(len, writes[1:-3])), 320 * 480 * 2)
        self.assertEqual(writes[-3], encode_orientation(Orientation.LANDSCAPE))
        # 前のプロセスが終わるときに消しているので、点けてから明るさを決める
        self.assertEqual(writes[-2], encode_command(Command.SCREEN_ON))
        self.assertEqual(writes[-1], encode_command(Command.SET_BRIGHTNESS, 178))

    def test_blank_turns_the_screen_off_and_unblank_turns_it_back_on(self):
        self.display.blank()
        self.display.unblank(brightness=25)
        self.assertEqual(self.transport.writes, [encode_command(Command.SCREEN_OFF), encode_command(Command.SCREEN_ON),
                                                 encode_command(Command.SET_BRIGHTNESS, brightness_level(25))])

    def test_wrong_size_is_rejected_before_sending(self):
        with self.assertRaises(ValueError):
            self.display.show(Image.new("RGB", (320, 480)))
        self.assertEqual(self.transport.writes, [])

    def test_portrait_uses_portrait_orientation_and_size(self):
        display = TuringRevA(self.transport, portrait=True)
        self.assertEqual((display.width, display.height), (320, 480))
        display.initialize(brightness=30)
        self.assertEqual(self.transport.writes[-3], encode_orientation(Orientation.PORTRAIT))
        display.show(Image.new("RGB", (320, 480)))
        self.assertIn(encode_command(Command.DISPLAY_BITMAP, 0, 0, 319, 479), self.transport.writes)
        self.assertEqual(TuringRevA(FakeTransport(), flipped=True, portrait=True).orientation,
                         Orientation.REVERSE_PORTRAIT)

    def test_flip_uses_reverse_landscape(self):
        TuringRevA(self.transport, flipped=True).initialize(brightness=30)
        self.assertEqual(self.transport.writes[-3][6], 103)


class Panel(FakeTransport):
    """届いたとおりに画素を並べるパネルの代わり（横向き 480×320）。規則に反する送り方なら失敗する。"""

    def __init__(self):
        super().__init__()
        self.pixels = bytearray(480 * 320 * 2)
        self.waiting = []  # これから届く画素の行（書く位置・長さ）
        self.sent = 0

    def write(self, data: bytes) -> None:
        super().write(data)
        self.sent += len(data)
        if not self.waiting:
            assert len(data) == 6, "コマンドは 1 つずつ送る"
            if data[5] == Command.DISPLAY_BITMAP:
                x, y = (data[0] << 2) | (data[1] >> 6), ((data[1] & 63) << 4) | (data[2] >> 4)
                ex, ey = ((data[2] & 15) << 6) | (data[3] >> 2), ((data[3] & 3) << 8) | data[4]
                self.waiting = [((row * 480 + x) * 2, (ex - x + 1) * 2) for row in range(y, ey + 1)]
            return
        assert len(data) % 64 == 0, "画素は 64 バイトの倍数で区切る"
        while data:
            position, length = self.waiting.pop(0)
            part, data = data[:length], data[length:]
            self.pixels[position:position + len(part)] = part
            if len(part) < length:
                self.waiting.insert(0, (position + len(part), length - len(part)))


class PartialUpdateTest(unittest.TestCase):
    """全画面の転送は約 1.87 秒かかるので、変わった区画だけを送る（2026-12-25）。"""

    def setUp(self):
        self.panel = Panel()
        self.display = TuringRevA(self.panel)
        self.image = Image.new("RGB", (480, 320), (0, 0, 0))
        ImageDraw.Draw(self.image).ellipse((40, 40, 200, 200), fill=(0, 145, 255))
        self.display.show(self.image)

    def changed(self, *boxes, color=(255, 255, 255)):
        image = self.image.copy()
        for box in boxes:
            ImageDraw.Draw(image).rectangle(box, fill=color)
        return image

    def test_panel_shows_exactly_the_new_image(self):
        steps = (self.changed((400, 12, 423, 25)), self.changed((0, 0, 0, 0), (479, 319, 479, 319)),
                 self.changed((30, 50, 90, 170), (250, 100, 300, 130), color=(255, 146, 48)),
                 self.changed((0, 0, 479, 319)), self.image)
        for number, image in enumerate(steps):
            with self.subTest(number=number):
                self.display.show(image)
                self.assertEqual(self.panel.pixels, to_rgb565le(image))
                self.assertEqual(self.panel.waiting, [])

    def test_only_the_changed_tiles_are_sent(self):
        self.panel.sent = 0
        self.display.show(self.changed((412, 12, 423, 25)))  # 時刻の 1 桁
        self.assertEqual(self.panel.sent, 6 + 64 * 32 * 2)  # 横 2 区画・縦 2 区画
        self.panel.sent = 0
        self.display.show(self.changed((412, 12, 423, 25)))  # 同じ画像なら何も送らない
        self.assertEqual(self.panel.sent, 0)

    def test_regions_cover_every_difference_and_are_32_pixels_wide(self):
        boxes = ((5, 5, 6, 6), (100, 0, 164, 40), (100, 41, 300, 60), (470, 310, 479, 319))
        regions = changed_regions(self.image, self.changed(*boxes, color=(9, 0, 0)))
        self.assertTrue(all((r - l) % 32 == 0 and l % 32 == 0 for l, _, r, _ in regions))
        covered = [[any(l <= x < r and t <= y < b for l, t, r, b in regions) for x in range(480)] for y in range(320)]
        for left, top, right, bottom in boxes:
            self.assertTrue(all(covered[y][x] for y in range(top, bottom + 1) for x in range(left, right + 1)))
        self.assertEqual(sum((r - l) * (b - t) for l, t, r, b in regions), sum(map(sum, covered)))  # 重なりが無い

    def test_whole_frame_after_waking_failing_and_once_an_hour(self):
        whole = 6 + 480 * 320 * 2
        self.display.blank()
        self.display.unblank(35)
        self.panel.sent = 0
        self.display.show(self.image)
        self.assertEqual(self.panel.sent, whole)
        with self.assertRaises(OSError):  # 途中で失敗したら、次は全画面
            original, self.panel.write = self.panel.write, lambda data: (_ for _ in ()).throw(OSError("失敗"))
            self.display.show(self.changed((0, 0, 9, 9)))
        self.panel.write = original
        self.panel.sent = 0
        self.display.show(self.changed((0, 0, 9, 9)))
        self.assertEqual(self.panel.sent, whole)
        sizes = []
        for number in range(FULL_FRAME_EVERY + 1):
            self.panel.sent = 0
            self.display.show(self.changed((0, 0, number % 2, 9)))
            sizes.append(self.panel.sent)
        self.assertTrue(all(s < whole for s in sizes[:-1]))
        self.assertEqual(sizes[-1], whole)

    def test_portrait_panel_is_a_multiple_of_the_tile(self):
        display = TuringRevA(FakeTransport(), portrait=True)
        image = Image.new("RGB", (320, 480))
        display.show(image)
        display.transport.writes.clear()
        ImageDraw.Draw(image := image.copy()).point((319, 479), fill=(255, 0, 0))
        display.show(image)
        header, *pixels = display.transport.writes
        self.assertEqual(header, encode_command(Command.DISPLAY_BITMAP, 288, 464, 319, 479))
        self.assertEqual(sum(map(len, pixels)), 32 * 16 * 2)


class WriteTest(unittest.TestCase):
    def test_a_partly_sent_transfer_is_an_error(self):
        # pyusb は、時間切れで一部だけ送れたとき、例外を出さずに送れた長さを返す（2026-12-25）
        from claude_usage_display.turzx_usb import TurzxUsbTransport

        device = mock.Mock()
        for transport in (UsbTransport(device), TurzxUsbTransport(device, 1, 0x81)):
            device.write.return_value = 64
            transport.write(bytes(64))
            with self.assertRaises(IncompleteWrite):
                transport.write(bytes(128))


class LocationTest(unittest.TestCase):
    def test_matches_the_location_id_of_system_profiler(self):
        # 2026-10-15 にこの Mac の ioreg -p IOUSB で確かめた組（3.5 インチ・カメラ・外付けのディスク）
        self.assertEqual(location_id(0, (1, 1, 1)), 0x00111000)
        self.assertEqual(location_id(0, (1, 1, 2)), 0x00112000)
        self.assertEqual(location_id(3, (2, 4)), 0x03240000)
        self.assertEqual(location_id(2, None), 0x02000000)


if __name__ == "__main__":
    unittest.main()

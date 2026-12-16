from dataclasses import dataclass
import struct
import zlib

from enum import IntEnum, IntFlag
from typing import Any, BinaryIO, NamedTuple as T, TypeAlias
from io import BufferedReader, BytesIO

from krita import *

try:
    from PyQt6.QtWidgets import QFileDialog
    from PyQt6.QtCore import QByteArray
except:
    from PyQt5.QtWidgets import QFileDialog
    from PyQt5.QtCore import QByteArray


class Point(T):
    x: int
    y: int

class Fixed(T):
    lhs: int
    rhs: int

class Rect(T):
    x: int
    y: int
    w: int
    h: int


# unsigned int
def read_uint(f: BufferedReader, size: int) -> int:
    return int.from_bytes(f.read(size), byteorder="little", signed=False)

def read_bytes(f: BufferedReader, amount: int) -> bytes:
    return f.read(amount)

# signed int
def read_sint(f: BufferedReader, size: int) -> int:
    return int.from_bytes(f.read(size), byteorder="little", signed=True)

# fixed point
def read_fixed(f: BufferedReader) -> Fixed:
    # TODO: check if this is correct?
    return Fixed(read_uint(f,2), read_uint(f,2))

# floating
def read_float(f: BufferedReader, size: int) -> float:
    return struct.unpack("f", f.read(size))[0]

# pixel
def read_pixels(f: BufferedReader, size: int) -> bytes:
    return f.read(size)

# str
def read_string(f: BufferedReader) -> str:
    length = read_uint(f, 2)
    return f.read(length).decode("utf-8")

def read_ignore(f: BufferedReader, size: int) -> None:
    _ = f.seek(size, 1)

def write_uint(f: BinaryIO, value: int, size: int) -> None:
    f.write(value.to_bytes(size, byteorder="little", signed=False))

def write_sint(f: BinaryIO, value: int, size: int) -> None:
    f.write(value.to_bytes(size, byteorder="little", signed=True))

def write_fixed(f: BinaryIO, value: Fixed) -> None:
    write_uint(f, value.lhs, 2)
    write_uint(f, value.rhs, 2)

def write_string(f: BinaryIO, s: str) -> None:
    data = s.encode("utf-8")
    write_uint(f, len(data), 2)
    f.write(data)

def write_zeros(f: BinaryIO, amount: int) -> None:
    f.write(bytes(amount))

def write_chunk(f: BinaryIO, chunk_type: int, data: bytes) -> None:
    write_uint(f, len(data) + 4 + 2, 4)  # size includes the 6 byte chunk header
    write_uint(f, chunk_type, 2)
    f.write(data)


def swap_red_blue(data: bytes) -> bytes:
    """RGBA <-> BGRA for 8-bit, 4-channel pixel data (Krita stores RGBA U8 as BGRA)."""
    arr = bytearray(data)
    arr[0::4], arr[2::4] = arr[2::4], arr[0::4]
    return bytes(arr)


class ChunkType(IntEnum):
    PALETTE_OLD0   = 0x0004
    PALETTE_OLD1   = 0x0011
    LAYER          = 0x2004
    CEL            = 0x2005
    CEL_EXTRA      = 0x2006
    COLOR_PROFILE  = 0x2007
    EXTERNAL_FILES = 0x2008
    MASK           = 0x2016 # Deprecated
    PATH           = 0x2017 # Unused
    TAGS           = 0x2018
    PALETTE        = 0x2019
    USER_DATA      = 0x2020
    SLICE          = 0x2022
    TILESET        = 0x2023

ASE_CHUNK_TYPE_NAMES = {
    ChunkType.PALETTE_OLD0:   "Old palette chunk (0)",
    ChunkType.PALETTE_OLD1:   "Old palette chunk (1)",
    ChunkType.LAYER:          "Layer chunk",
    ChunkType.CEL:            "Cel chunk",
    ChunkType.CEL_EXTRA:      "Cel extra chunk",
    ChunkType.COLOR_PROFILE:  "Color profile chunk",
    ChunkType.EXTERNAL_FILES: "External files chunk",
    ChunkType.MASK:           "Mask chunk (DEPRECATED)",
    ChunkType.PATH:           "Path chunk (UNUSED)",
    ChunkType.TAGS:           "Tags chunk",
    ChunkType.PALETTE:        "Palette chunk",
    ChunkType.USER_DATA:      "User data chunk",
    ChunkType.SLICE:          "Slice chunk",
    ChunkType.TILESET:        "Tileset chunk",
}



@dataclass
class Layer:
    layer_flags: int
    layer_type:  int
    child_level: int
    blend_mode:  int
    opacity: int
    name: str
    tileset_idx: int|None
    uuid: bytes|None

class LayerFlags(IntFlag):
    VISIBLE            = 0b0000_0001
    EDITABLE           = 0b0000_0010
    LOCK_MOVEMENT      = 0b0000_0100
    BACKGROUND         = 0b0000_1000
    PREFER_LINKED_CELS = 0b0001_0000
    GROUP_COLLAPSED    = 0b0010_0000
    REFERENCE_LAYER    = 0b0100_0000

class LayerType(IntEnum):
    NORMAL  = 0
    GROUP   = 1
    TILEMAP = 2

def read_chunk_layer(f: BufferedReader, use_uuid: bool):
    layer_flags = read_uint(f, 2)
    layer_type  = read_uint(f, 2)
    child_level = read_uint(f, 2)
    _layer_width_ignored  = read_ignore(f, 2)
    _layer_height_ignored = read_ignore(f, 2)
    blend_mode = read_uint(f, 2)
    opacity    = read_uint(f, 1)
    _reserved = read_ignore(f, 3)
    name = read_string(f)

    print("      type: ", layer_type)
    print("      flags:", layer_flags)
    print("      child level:", child_level)
    print("      blend mode: ", blend_mode)
    print("      opacity:    ", opacity)
    print("      name:       ", name)

    tileset_idx = read_uint(f, 4) if layer_type == LayerType.TILEMAP else None
    uuid = read_bytes(f, 16) if use_uuid else None

    return Layer(
        layer_flags,
        layer_type,
        child_level,
        blend_mode,
        opacity,
        name,
        tileset_idx,
        uuid
    )

def write_chunk_layer(layer: Layer, use_uuid: bool) -> bytes:
    b = BytesIO()
    write_uint(b, layer.layer_flags, 2)
    write_uint(b, layer.layer_type, 2)
    write_uint(b, layer.child_level, 2)
    write_uint(b, 0, 2)  # default layer width (ignored)
    write_uint(b, 0, 2)  # default layer height (ignored)
    write_uint(b, layer.blend_mode, 2)
    write_uint(b, layer.opacity, 1)
    write_zeros(b, 3)
    write_string(b, layer.name)
    if layer.layer_type == LayerType.TILEMAP:
        assert layer.tileset_idx is not None
        write_uint(b, layer.tileset_idx, 4)
    if use_uuid:
        assert layer.uuid is not None and len(layer.uuid) == 16
        b.write(layer.uuid)
    return b.getvalue()


RawPixelData: TypeAlias = tuple[int, int, bytes]
TilesData: TypeAlias = tuple[int, int, int, int, int, int, int, bytes]

@dataclass
class Cel:
    layer_idx: int
    pos: Point
    opacity: int
    cel_type: int
    z_index: int
    data: int | RawPixelData | TilesData

    flags:  int|None = None
    width:  Fixed|None = None
    height: Fixed|None = None
    precise_pos: tuple[Fixed, Fixed] | None = None

class CelType(IntEnum):
    IMG_RAW      = 0
    LINKED       = 1
    IMG_COMP     = 2
    TILEMAP_COMP = 3



def read_chunk_cel(f: BufferedReader, size: int) -> Cel:
    layer_idx = read_uint(f, 2)
    x_pos     = read_sint(f, 2)
    y_pos     = read_sint(f, 2)
    opacity   = read_uint(f, 1)
    cel_type  = read_uint(f, 2)
    z_index   = read_sint(f, 2)
    _reserved = read_ignore(f,5)
    print("      layer_idx:", layer_idx)
    print("      x_pos:    ", x_pos)
    print("      y_pos:    ", y_pos)
    print("      opacity:  ", opacity)
    print("      cel_type: ", cel_type)
    print("      z_index:  ", z_index)

    size -= 16  # preceding read bytes

    match cel_type:
        case CelType.IMG_RAW:
            print("!!cel type is 0 (IMG_RAW)!")
            cel_w = read_uint(f, 2)
            cel_h = read_uint(f, 2)

            size -= 4

            print("        cel_w:", cel_w)
            print("        cel_h:", cel_h)

            pixels = read_pixels(f, size)
            print(f"        pixels len: {len(pixels)}")
            data = (cel_w, cel_h, pixels)
        case CelType.LINKED:
            print("        !!cel type is 1 (LINKED!")
            data = read_uint(f, 2)
        case CelType.IMG_COMP:
            print("        !!cel type is 2 (IMG_COMP)!")
            cel_w = read_uint(f, 2)
            cel_h = read_uint(f, 2)

            size -= 4

            print("        cel_w:", cel_w)
            print("        cel_h:", cel_h)

            pixels_compressed = read_pixels(f, size)
            pixels = zlib.decompress(pixels_compressed)
            print(f"        pixels len: {len(pixels)}")
            data = (cel_w, cel_h, pixels)
        case CelType.TILEMAP_COMP:
            print("          !!cel type is 3 (TILEMAP_COMP!")
            tiles_w   = read_uint(f, 2)
            tiles_h   = read_uint(f, 2)
            tiles_bpp = read_uint(f, 2)
            bitmask_tile_id   = read_uint(f, 4)
            bitmask_x_flip    = read_uint(f, 4)
            bitmask_y_flip    = read_uint(f, 4)
            bitmask_diag_flip = read_uint(f, 4)
            _reserved = read_ignore(f, 10)

            size -= 32

            tiles_compressed = read_bytes(f, size)
            tiles = zlib.decompress(tiles_compressed)
            data = (
                tiles_w,
                tiles_h,
                tiles_bpp,
                bitmask_tile_id,
                bitmask_x_flip,
                bitmask_y_flip,
                bitmask_diag_flip,
                tiles
            )
            raise NotImplementedError(f"Compressed tilemap is not yet supported.")
        case _: # invalid
            raise Exception(f"Invalid cel type `{cel_type}`")
    return Cel(layer_idx, Point(x_pos,y_pos), opacity, cel_type, z_index, data)

def write_chunk_cel(cel: Cel) -> bytes:
    # NOTE: like `read_chunk_cel`, image cel data holds *uncompressed* pixels;
    # compression happens here.
    b = BytesIO()
    write_uint(b, cel.layer_idx, 2)
    write_sint(b, cel.pos.x, 2)
    write_sint(b, cel.pos.y, 2)
    write_uint(b, cel.opacity, 1)
    write_uint(b, cel.cel_type, 2)
    write_sint(b, cel.z_index, 2)
    write_zeros(b, 5)

    match cel.cel_type:
        case CelType.IMG_RAW | CelType.IMG_COMP:
            assert isinstance(cel.data, tuple)
            w, h, pixels = cel.data[:3]
            write_uint(b, w, 2)
            write_uint(b, h, 2)
            b.write(zlib.compress(pixels) if cel.cel_type == CelType.IMG_COMP else pixels)
        case CelType.LINKED:
            assert isinstance(cel.data, int)
            write_uint(b, cel.data, 2)
        case _:
            raise NotImplementedError(f"Writing cel type {cel.cel_type} is not supported")
    return b.getvalue()

def read_chunk_cel_extra(f: BufferedReader, cel: Cel) -> None:
    flags = read_uint(f, 4)
    precise_x = read_fixed(f)
    precise_y = read_fixed(f)
    width  = read_fixed(f)
    height = read_fixed(f)
    _reserved = read_ignore(f, 16)

    cel.flags = flags
    cel.precise_pos = (precise_x, precise_y)
    cel.width = width
    cel.height = height



# TODO? replace with just `list[Cel]`?
@dataclass
class Frame:
    cels: list[Cel]
    duration: int = 100  # milliseconds


@dataclass
class ColorProfile:
    profile_type: int
    flags: bool
    gamma: Fixed
    data: bytes|None = None

class ColorProfileType(IntEnum):
    PROFILE_NONE = 0
    PROFILE_SRGB = 1
    PROFILE_ICC  = 2

def read_chunk_color_profile(f: BufferedReader) -> ColorProfile:
    profile_type  = read_uint(f, 2)
    profile_flags = read_uint(f, 2)
    gamma = read_fixed(f)
    _reserved = read_ignore(f,8)

    print("      type: ", profile_type)
    print("      flags:", profile_flags)
    print("      gamma:", gamma)

    icc_data = None

    if profile_type == ColorProfileType.PROFILE_ICC:
        print("       ICC profile!")
        icc_len = read_uint(f, 4)
        print("       icc data len:", icc_len)
        icc_data = f.read(icc_len)
        print("       icc data:", f"({len(icc_data)} bytes...)")
    return ColorProfile(profile_type, bool(profile_flags), gamma, icc_data)

def write_chunk_color_profile(profile: ColorProfile) -> bytes:
    b = BytesIO()
    write_uint(b, profile.profile_type, 2)
    write_uint(b, int(profile.flags), 2)
    write_fixed(b, profile.gamma)
    write_zeros(b, 8)
    if profile.profile_type == ColorProfileType.PROFILE_ICC:
        assert profile.data is not None
        write_uint(b, len(profile.data), 4)
        b.write(profile.data)
    return b.getvalue()



# TODO: external files chunk


@dataclass
class Tag:
    from_frame: int
    to_frame: int
    loop_direction: int
    repeat_times: int
    name: str


def read_tags_chunk(f: BufferedReader) -> list[Tag]:
    num_tags = read_uint(f, 2)
    print("      num tags:", num_tags)
    _reserved0 = read_ignore(f, 8)

    tags: list[Tag] = []

    for _ in range(num_tags):
        from_frame = read_uint(f, 2)
        to_frame   = read_uint(f, 2)
        loop_direction = read_uint(f, 1)
        repeat_times   = read_uint(f, 2)

        _reserved1  = read_ignore(f, 6)
        _deprecated = read_ignore(f, 3)
        _reserved2  = read_ignore(f, 1)

        name = read_string(f)

        print("      tag between:", f"{from_frame}-{to_frame}")
        print("      loop dir:", loop_direction)
        print("      repeat:", repeat_times)
        print("      tag name:", name)

        tags.append(Tag(from_frame, to_frame, loop_direction, repeat_times, name))
    return tags


class Color(T):
    r: int
    g: int
    b: int
    a: int
    name: None|str

@dataclass
class Palette:
    size: int
    colors: list[Color]

def read_palette_chunk(f: BufferedReader):
    pal_size  = read_uint(f, 4)
    first_idx = read_uint(f, 4)
    last_idx  = read_uint(f, 4)
    _reserved = read_ignore(f, 8)

    print("      pal size:", pal_size)
    print("      first idx:", first_idx)
    print("      last idx: ", last_idx)

    colors: list[Color] = []
    for _ in range(first_idx, last_idx+1):
        flags = read_uint(f, 2)
        r = read_uint(f, 1)
        g = read_uint(f, 1)
        b = read_uint(f, 1)
        a = read_uint(f, 1)
        name = read_string(f) if (flags & 0b1) == 1 else None
        colors.append(Color(r, g, b, a, name))
    return Palette(pal_size, colors)

def write_palette_chunk(pal: Palette) -> bytes:
    b = BytesIO()
    write_uint(b, len(pal.colors), 4)
    write_uint(b, 0, 4)                    # first color index
    write_uint(b, len(pal.colors) - 1, 4)  # last color index
    write_zeros(b, 8)
    for c in pal.colors:
        write_uint(b, 0b1 if c.name is not None else 0, 2)
        write_uint(b, c.r, 1)
        write_uint(b, c.g, 1)
        write_uint(b, c.b, 1)
        write_uint(b, c.a, 1)
        if c.name is not None:
            write_string(b, c.name)
    return b.getvalue()

def read_palette_chunk_old(f: BufferedReader):
    # TODO? does this work correctly for both old chunk ver.0 and ver.1?
    packets  = read_uint(f, 2)

    print("      pal packets:", packets)
    colors: list[Color] = []
    pal_size = 0

    for _ in range(packets):
        _to_skip = read_uint(f, 1)   # ?
        num_colors  = read_uint(f, 1)
        num_colors = 256 if num_colors == 0 else num_colors
        pal_size += num_colors

        for _ in range(num_colors):
            r = read_uint(f, 1)
            g = read_uint(f, 1)
            b = read_uint(f, 1)
            colors.append(Color(r, g, b, 255, None))
    return Palette(pal_size, colors)



# TODO!! actually handle user data for objects/chunks...
@dataclass
class UserData:
    text:       str | None
    color:      Color | None
    properties: Any | None

def read_user_data_chunk(f: BufferedReader):
    flags = read_uint(f, 4)
    print("      user data flags:", bin(flags))

    text = read_string(f) if (flags & 0b1) != 0 else None

    color = None
    if (flags & 0b10) != 0:
        r = read_uint(f, 1)
        g = read_uint(f, 1)
        b = read_uint(f, 1)
        a = read_uint(f, 1)
        color = Color(r, g, b, a, None)

    properties = None
    if (flags & 0b100) != 0:
        raise NotImplementedError("Properties maps not handled yet")

    print("      text: ", text)
    print("      color:", color)
    print("      properties:", properties)

    return UserData(text, color, properties)



@dataclass
class AsepriteFileHeader:
    num_frames: int
    bounds: Point
    bpp: int
    flags: int
    speed: int
    trans_idx: int
    num_colors: int
    px_size: Point
    grid: Rect

class AsepriteFileHeaderFlags(IntFlag):
    LAYER_OPACITY_VALID         = 0b001
    LAYER_BLEND_OPACITY_VALID   = 0b010
    LAYER_HAS_UUID              = 0b100

def read_ase_header(f: BufferedReader):
    file_size = read_uint(f, 4)
    magic = read_uint(f, 2)

    print("File size:", file_size)
    print(f"Magic number: 0x{magic:04X} (valid? {magic == 0xA5E0})")

    if magic != 0xA5E0:
        print("Invalid aseprite file! returning...")
        f.close()
        return

    num_frames = read_uint(f, 2)
    width  = read_uint(f, 2)
    height = read_uint(f, 2)
    bpp    = read_uint(f, 2)
    flags  = read_uint(f, 4)
    speed  = read_uint(f, 2)

    _reserved0 = read_ignore(f,4)
    _reserved1 = read_ignore(f,4)

    trans_idx = read_uint(f,1)

    # 3 ignore bytes
    read_ignore(f, 3)

    num_colors = read_uint(f, 2)

    px_w  = read_uint(f, 1)
    px_h  = read_uint(f, 1)

    grid_x = read_sint(f, 2)
    grid_y = read_sint(f, 2)

    grid_w = read_uint(f, 2)
    grid_h = read_uint(f, 2)

    # 84 zero bytes...
    read_ignore(f, 84)

    print("Frames:", num_frames)
    print("Width: ", width)
    print("Height:", height)
    print("bpp:   ", 8)
    print("flags: ", flags)
    print("trans pal idx:", trans_idx)
    print("colors:", num_colors)
    print("px_w:  ", px_w)
    print("px_h:  ", px_h)
    print("grid_x:", grid_x)
    print("grid_y:", grid_y)
    print("grid_w:", grid_w)
    print("grid_h:", grid_h)

    return AsepriteFileHeader(
        num_frames,
        Point(width, height),
        bpp,
        flags,
        speed,
        trans_idx,
        num_colors,
        Point(px_w, px_h),
        Rect(grid_x, grid_y, grid_w, grid_h)
    )

ASE_HEADER_SIZE = 128
ASE_FRAME_HEADER_SIZE = 16

def write_ase_header(f: BinaryIO, header: AsepriteFileHeader, file_size: int) -> None:
    write_uint(f, file_size, 4)
    write_uint(f, 0xA5E0, 2)
    write_uint(f, header.num_frames, 2)
    write_uint(f, header.bounds.x, 2)
    write_uint(f, header.bounds.y, 2)
    write_uint(f, header.bpp, 2)
    write_uint(f, header.flags, 4)
    write_uint(f, header.speed, 2)
    write_zeros(f, 4 + 4)
    write_uint(f, header.trans_idx, 1)
    write_zeros(f, 3)
    write_uint(f, header.num_colors, 2)
    write_uint(f, header.px_size.x, 1)
    write_uint(f, header.px_size.y, 1)
    write_sint(f, header.grid.x, 2)
    write_sint(f, header.grid.y, 2)
    write_uint(f, header.grid.w, 2)
    write_uint(f, header.grid.h, 2)
    write_zeros(f, 84)



@dataclass
class AsepriteFile:
    header:  AsepriteFileHeader
    palette: Palette | None
    layers:  list[Layer]
    frames:  list[Frame]
    color_profile: ColorProfile | None
    # external_files # TODO
    tags:      list[Tag] | None
    user_data: list[UserData] | None  #TODO!!!
    # slice     # TODO
    # tileset   # TODO

def read_ase_file(filename: str):
    with open(filename, "rb") as f:
        header = read_ase_header(f)

        if header is None:
            return

        print()
        print("Individual frames:")

        frames: list[Frame] = []
        layers: list[Layer] = []
        color_profile = None
        palette = None
        tags = None
        user_data: list[UserData] = []

        for frame in range(header.num_frames):
            print(" Frame", frame)
            frame_bytes = read_uint(f, 4)
            frame_magic = read_uint(f, 2)

            if frame_magic != 0xF1FA:
                print("Invalid frame magic number! returning...")
                return

            frame_chunks_old = read_uint(f, 2)
            frame_duration   = read_uint(f, 2)
            _frame_reserved  = read_ignore(f, 2)
            frame_chunks_new = read_uint(f, 4)

            print("  Bytes:", frame_bytes)
            # print("  Valid:", frame_magic == 0xF1FA)
            print("  Duration:", frame_duration)
            print("  Chunks (old):", frame_chunks_old)
            print("  Chunks (new):", frame_chunks_new)

            frame_chunks = frame_chunks_old if frame_chunks_new == 0 else frame_chunks_new

            chunk_types: list[ChunkType] = []
            # TODO: handle for tags etc...

            cels: list[Cel] = []

            for chunk in range(frame_chunks):
                print()
                print("  Chunk", chunk)
                chunk_size = read_uint(f, 4)
                print("    Chunk size:", chunk_size)
                chunk_type = read_uint(f, 2)
                print("    Chunk type:", f"0x{chunk_type:04x} ({ASE_CHUNK_TYPE_NAMES[chunk_type]})")

                chunk_size = chunk_size - 4 - 2

                match chunk_type:
                    case ChunkType.PALETTE_OLD0:
                        palette_ = read_palette_chunk_old(f)
                        if palette is None:
                            palette = palette_
                    case ChunkType.PALETTE_OLD1:
                        # TODO: does this one work correctly? (is this chunk ever used anyway...?)
                        palette_ = read_palette_chunk_old(f)
                        if palette is None:
                            palette = palette_
                    case ChunkType.LAYER:
                        layers.append(read_chunk_layer(f, header.flags & 0b100 != 0))
                    case ChunkType.CEL:
                        cels.append(read_chunk_cel(f, chunk_size))
                    case ChunkType.CEL_EXTRA:
                        # TODO: check if this one works too?
                        read_chunk_cel_extra(f, cels[-1])
                    case ChunkType.COLOR_PROFILE:
                        color_profile = read_chunk_color_profile(f)
                    case ChunkType.TAGS:
                        tags = read_tags_chunk(f)
                    case ChunkType.PALETTE:
                        palette = read_palette_chunk(f)
                    case ChunkType.USER_DATA:
                        user_data.append(read_user_data_chunk(f))
                    case _:
                        chunk_data = read_bytes(f, chunk_size)
                        print("    Chunk data:", f"({len(chunk_data)} bytes...)")
                        raise NotImplementedError(f"Currently not implemented for type: {chunk_type}")

                chunk_types.append(chunk_type)
            frames.append(Frame(cels, frame_duration))
            print("  Final chunk types:")
            [print(f"    {ASE_CHUNK_TYPE_NAMES[x]} ({hex(x)})") for x in chunk_types]

        print()
        print("got to the end!")

        return AsepriteFile(
            header,
            palette,
            layers,
            frames,
            color_profile,
            # external_files # TODO
            tags,
            user_data,  #TODO!!!
            # slice     # TODO
            # tileset   # TODO
        )



def indexed_to_rgba(data: bytes, pal: Palette, bg_idx: int):
    for x in data:
        r,g,b,a,_ = pal.colors[x] if x != bg_idx else (0, 0, 0, 0, None)
        yield r
        yield g
        yield b
        yield a

# Index = aseprite blend mode id, value = Krita composite op id
BLEND_MODES = [
    "normal",          # 0  normal
    "multiply",        # 1  multiply
    "screen",          # 2  screen
    "overlay",         # 3  overlay
    "darken",          # 4  darken
    "lighten",         # 5  lighten
    "dodge",           # 6  color dodge
    "burn",            # 7  color burn
    "hard_light",      # 8  hard light
    "soft_light_svg",  # 9  soft light
    "diff",            # 10 difference
    "exclusion",       # 11 exclusion
    "hue",             # 12 hue
    "saturation",      # 13 saturation
    "color",           # 14 color
    "luminize",        # 15 luminosity
    "add",             # 16 addition
    "subtract",        # 17 subtract
    "divide",          # 18 divide
]

def krita_blend_to_ase(mode: str) -> int:
    # Krita has many more blend modes than aseprite; fall back to normal.
    return BLEND_MODES.index(mode) if mode in BLEND_MODES else 0

def load_document_from_ase(ase: AsepriteFile, name: str):
    app = Krita.instance()

    if ase.header.bpp == 16:
        color_mode = "GRAYA"
    else:
        color_mode = "RGBA"

    d = app.createDocument(
        ase.header.bounds.x,
        ase.header.bounds.y,
        name,
        color_mode,
        "U8",
        "",
        300.0
    )

    print("created document!")

    # TODO: is this always created?
    tmp_bg = d.nodeByName("Background")

    root = d.rootNode()

    parent_node_stack = [root]
    last_node = None
    last_child_level = 0

    nodes = []
    groups_to_collapse = []

    for layer in ase.layers:
        print("Layer name:", layer.name)
        print("child level:", layer.child_level)

        if last_node is not None and layer.child_level != last_child_level:
            if layer.child_level < last_child_level:
                i = last_child_level
                while layer.child_level < i:
                    parent_node_stack.pop()
                    i -= 1
            else:
                parent_node_stack.append(last_node)

        if layer.layer_type == 2:
            raise NotImplementedError("Tilemap layer is not implemented")

        node = d.createNode(
            layer.name,
            "paintLayer" if layer.layer_type == 0 else "groupLayer"
        )

        node.setVisible((layer.layer_flags & LayerFlags.VISIBLE) != 0)
        node.setLocked(not (layer.layer_flags & LayerFlags.EDITABLE) != 0)

        if layer.layer_type == LayerType.GROUP and (layer.layer_flags & LayerFlags.GROUP_COLLAPSED) != 0:
            groups_to_collapse.append(node)

        node.setOpacity(255 if layer.layer_type == 1 else layer.opacity)

        node.setBlendingMode(BLEND_MODES[layer.blend_mode])

        # TODO: check layers to see if this is actually required?
        if len(ase.frames) > 1:
            node.enableAnimation()

        parent_node_stack[-1].addChildNode(node, None)
        nodes.append(node)

        last_node = node
        last_child_level = layer.child_level

    if len(ase.frames) > 1:
        d.setPlayBackRange(0,len(ase.frames))

    for i,frame in enumerate(ase.frames):
        print(f"  frame: {i}")
        d.setCurrentTime(i)
        print("   current time:", d.currentTime())
        for cel in frame.cels:
            match cel.cel_type:
                case CelType.IMG_RAW | CelType.IMG_COMP:
                    print("   img cel type!")
                    node = nodes[cel.layer_idx]

                    x, y = cel.pos
                    w, h, data = cel.data

                    if ase.header.bpp == 32:    # RGBA -> Krita's BGRA
                        pixel_bytes = swap_red_blue(data)
                    elif ase.header.bpp == 16:  # Grayscale: (value, alpha) is already Krita's GRAYA U8 layout
                        pixel_bytes = bytes(data)
                    else:                       # Indexed
                        bg_idx = ase.header.trans_idx if (ase.layers[cel.layer_idx].layer_flags & LayerFlags.BACKGROUND) == 0 else -1
                        assert ase.palette is not None
                        pixel_bytes = swap_red_blue(bytes(indexed_to_rgba(data, ase.palette, bg_idx)))

                    node.setPixelData(QByteArray(pixel_bytes), x, y, w, h)

                    if len(ase.frames) > 1:
                        d.setActiveNode(node)
                        app.action("add_blank_frame").trigger()

                case CelType.LINKED:
                    print("   linked cel type!")
                    raise NotImplementedError("Linked cels not implemented... yet")
                case CelType.TILEMAP_COMP:
                    print("   tilemap cel!")
                    raise NotImplementedError("Tilemaps not implemented")

    # TODO: for some reason, attempting to set the group nodes to collapsed
    # like this does not seem to work, but running it in the plugin dev tools
    # console, it suddenly works perfectly...
    for node in groups_to_collapse:
        node.setCollapsed(True)

    # TODO: is it necessary to do it this way?
    tmp_bg.remove()

    # TODO: `AttributeError: 'Document' object has no attribute 'gridConfig'`
    # grid_config = d.gridConfig()
    # grid_config.setOffset((ase.header.grid.x,  ase.header.grid.y))
    # grid_config.setSpacing((
    #     16 if ase.header.grid.w == 0 else ase.header.grid.w,
    #     16 if ase.header.grid.h == 0 else ase.header.grid.h
    # ))
    # d.setGridConfig(grid_config)

    d.refreshProjection()
    app.activeWindow().addView(d)

KRITA_PAINT_TYPE = "paintlayer"
KRITA_GROUP_TYPE = "grouplayer"
KRITA_FILTER_TYPE = "filterlayer"
KRITA_SELECTION_MASK_TYPE = "selectionmask"
KRITA_MASK_TYPE_SUFFIX = "mask"


def is_mask(node: Node) -> bool:
    return node.type().endswith(KRITA_MASK_TYPE_SUFFIX)

def has_effect_masks(node: Node) -> bool:
    # Selection masks don't change how a layer looks.
    return any(is_mask(c) and c.type() != KRITA_SELECTION_MASK_TYPE for c in node.childNodes())

def content_rect(d: Document, node: Node) -> tuple[int, int, int, int]:
    """The canvas plus anything of the node sticking out past it, as (x, y, w, h)."""
    b = node.bounds()
    x0, y0 = min(0, b.x()), min(0, b.y())
    x1, y1 = max(d.width(), b.x() + b.width()), max(d.height(), b.y() + b.height())
    return x0, y0, x1 - x0, y1 - y0

def replace_with_paint_layer(d: Document, node: Node) -> Node:
    """Replace `node` with a paint layer holding its rendered result (masks etc. applied)."""
    x, y, w, h = content_rect(d, node)
    new = d.createNode(node.name(), KRITA_PAINT_TYPE)
    new.setPixelData(node.projectionPixelData(x, y, w, h), x, y, w, h)
    new.setOpacity(node.opacity())
    new.setBlendingMode(node.blendingMode())
    new.setVisible(node.visible())
    locked = node.locked()

    node.parentNode().addChildNode(new, node)  # directly above `node`
    node.remove()
    new.setLocked(locked)
    return new

def rasterize_layers(d: Document, group: Node) -> None:
    """Turn every layer except groups and filter layers into a plain paint layer.
    Groups with masks are flattened, since their masks act on the combined result."""
    for child in group.childNodes():
        t = child.type()
        if is_mask(child) or t == KRITA_FILTER_TYPE:
            continue
        if t == KRITA_GROUP_TYPE:
            if has_effect_masks(child):
                replace_with_paint_layer(d, child)
            else:
                rasterize_layers(d, child)
        elif t != KRITA_PAINT_TYPE or has_effect_masks(child):
            replace_with_paint_layer(d, child)

def bake_filter_layers(d: Document, group: Node) -> list[Node]:
    """Apply each visible filter layer to every paint layer below it in its
    group (including sub-groups), then remove it. Filter layer opacity and
    masks are ignored. Returns all paint layers in `group`."""
    below: list[Node] = []
    for child in group.childNodes():  # bottom-most first
        t = child.type()
        if t == KRITA_GROUP_TYPE:
            below += bake_filter_layers(d, child)
        elif t == KRITA_FILTER_TYPE:
            if child.visible():
                f = child.filter()
                for target in below:
                    x, y, w, h = content_rect(d, target)
                    locked = target.locked()
                    target.setLocked(False)
                    f.apply(target, x, y, w, h)
                    target.setLocked(locked)
            child.remove()
        elif t == KRITA_PAINT_TYPE:
            below.append(child)
    return below


def create_ase_from_document(d: Document) -> AsepriteFile:
    """Create an aseprite file from the current state of a Krita document.
    Works on a copy, so the open document isn't modified."""
    color_model = d.colorModel()
    if color_model not in ("RGBA", "GRAYA"):
        raise ValueError(f"Unsupported color model `{color_model}` (only RGB and grayscale can be exported)")
    if d.colorDepth() != "U8":
        raise ValueError(f"Unsupported color depth `{d.colorDepth()}` (only 8-bit integer can be exported)")

    copy = d.clone()
    try:
        copy.refreshProjection()
        copy.waitForDone()
        rasterize_layers(copy, copy.rootNode())
        bake_filter_layers(copy, copy.rootNode())
        copy.waitForDone()
        return _ase_from_baked_document(copy, bpp=32 if color_model == "RGBA" else 16)
    finally:
        copy.close()

def _ase_from_baked_document(d: Document, bpp: int) -> AsepriteFile:

    # Aseprite always has a palette, even in RGB/grayscale mode.
    palette = Palette(1, [Color(0, 0, 0, 0, None)])

    header = AsepriteFileHeader(
        num_frames=1,
        bounds=Point(d.width(), d.height()),
        bpp=bpp,
        flags=AsepriteFileHeaderFlags.LAYER_OPACITY_VALID | AsepriteFileHeaderFlags.LAYER_BLEND_OPACITY_VALID,
        speed=100,  # deprecated, aseprite uses the frame duration
        trans_idx=0,
        num_colors=len(palette.colors),
        px_size=Point(1, 1),
        grid=Rect(0, 0, 16, 16),
    )

    nodes = get_nodes(d.rootNode())
    layers = get_layers_from_nodes(nodes)
    frames = [Frame(get_cels(nodes, swap_rb=(bpp == 32)))]

    color_profile = ColorProfile(ColorProfileType.PROFILE_SRGB, False, Fixed(0, 0))

    return AsepriteFile(
        header,
        palette,
        layers,
        frames,
        color_profile,
        tags=None,
        user_data=None,
    )

def get_nodes(node: Node, child_level: int = 0) -> list[tuple[Node, int]]:
    nodes: list[tuple[Node, int]] = []

    for child in node.childNodes():
        if is_mask(child):
            continue
        nodes.append((child, child_level))
        if child.type() == KRITA_GROUP_TYPE:
            nodes += get_nodes(child, child_level + 1)

    return nodes

def get_layers_from_nodes(nodes: list[tuple[Node, int]]) -> list[Layer]:
    layers: list[Layer] = []

    for node, child_level in nodes:
        is_group = node.type() == KRITA_GROUP_TYPE

        flags = 0
        if node.visible():
            flags |= LayerFlags.VISIBLE
        if not node.locked():
            flags |= LayerFlags.EDITABLE
        if is_group and node.collapsed():
            flags |= LayerFlags.GROUP_COLLAPSED

        layer_type = LayerType.GROUP if is_group else LayerType.NORMAL
        opacity = 255 if is_group else node.opacity()

        layers.append(Layer(
            flags,
            layer_type,
            child_level,
            krita_blend_to_ase(node.blendingMode()),
            opacity,
            node.name(),
            tileset_idx=None,
            uuid=None,
        ))

    return layers

def get_cels(nodes: list[tuple[Node, int]], swap_rb: bool) -> list[Cel]:
    cels: list[Cel] = []

    for layer_idx, (node, _child_level) in enumerate(nodes):
        if node.type() == KRITA_GROUP_TYPE:
            continue  # aseprite groups have no pixel data

        rect = node.bounds()
        x, y, w, h = rect.x(), rect.y(), rect.width(), rect.height()
        if w <= 0 or h <= 0:
            continue  # empty layer -> no cel

        pixels = bytes(node.pixelData(x, y, w, h).data())
        if swap_rb:
            pixels = swap_red_blue(pixels)  # Krita BGRA -> aseprite RGBA

        cels.append(Cel(layer_idx, Point(x, y), 255, CelType.IMG_COMP, 0, (w, h, pixels)))

    return cels


def ase_file_to_bytes(ase: AsepriteFile) -> bytes:
    use_uuid = (ase.header.flags & AsepriteFileHeaderFlags.LAYER_HAS_UUID) != 0

    frames_data = BytesIO()
    for i, frame in enumerate(ase.frames):
        chunks: list[tuple[int, bytes]] = []
        if i == 0:
            if ase.color_profile is not None:
                chunks.append((ChunkType.COLOR_PROFILE, write_chunk_color_profile(ase.color_profile)))
            if ase.palette is not None:
                chunks.append((ChunkType.PALETTE, write_palette_chunk(ase.palette)))
            for layer in ase.layers:
                chunks.append((ChunkType.LAYER, write_chunk_layer(layer, use_uuid)))
        for cel in frame.cels:
            chunks.append((ChunkType.CEL, write_chunk_cel(cel)))

        body = BytesIO()
        for chunk_type, chunk_data in chunks:
            write_chunk(body, chunk_type, chunk_data)
        body_bytes = body.getvalue()

        write_uint(frames_data, ASE_FRAME_HEADER_SIZE + len(body_bytes), 4)
        write_uint(frames_data, 0xF1FA, 2)
        write_uint(frames_data, min(len(chunks), 0xFFFF), 2)  # old chunk count field
        write_uint(frames_data, frame.duration, 2)
        write_zeros(frames_data, 2)
        write_uint(frames_data, len(chunks), 4)
        frames_data.write(body_bytes)

    frames_bytes = frames_data.getvalue()
    out = BytesIO()
    write_ase_header(out, ase.header, ASE_HEADER_SIZE + len(frames_bytes))
    out.write(frames_bytes)
    return out.getvalue()

def save_ase_file(ase: AsepriteFile, filename: str) -> None:
    data = ase_file_to_bytes(ase)
    with open(filename, "wb") as f:
        f.write(data)


def load_main():
    file = QFileDialog().getOpenFileName(caption="Open Aseprite file...", filter="Aseprite files (*.ase *.aseprite)")

    print(f"File: {file[0]}" if file[0] else "No file selected!")
    ase_file_name = file[0]

    if not ase_file_name:
        print("No aseprite file! returning...")
    else:
        ase = read_ase_file(ase_file_name)
        if ase is not None:
            print(f"read aseprite file with size {ase.header.bounds} and {ase.header.num_frames} frame(s)")
            load_document_from_ase(ase, "abcd")

if __name__ == "__main__":
    load_main()

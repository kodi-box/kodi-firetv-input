"""Pure-Python QR Code generator (Byte mode, EC Level L, Versions 1-6) and PNG writer.

Zero third-party dependencies so it runs natively inside Kodi on Fire TV / Android / desktop.
"""

import struct
import zlib

# Version table for Error Correction Level L (single block for versions 1-5, 2 blocks for v6)
# Format: version: (size, total_data_codewords, ec_per_block, num_blocks, alignment_centers)
_VERSION_TABLE = {
    1: (21, 19, 7, 1, []),
    2: (25, 34, 10, 1, [6, 18]),
    3: (29, 55, 15, 1, [6, 22]),
    4: (33, 80, 20, 1, [6, 26]),
    5: (37, 108, 26, 1, [6, 30]),
    6: (41, 136, 18, 2, [6, 34]),
}

# Format info strings for EC Level L (01) and masks 0..7 (pre-computed with BCH(15,5) + XOR 0x5412)
_FORMAT_BITS_L = [
    0x77C4,  # mask 0
    0x72F3,  # mask 1
    0x7DAA,  # mask 2
    0x789D,  # mask 3
    0x662F,  # mask 4
    0x6318,  # mask 5
    0x6C41,  # mask 6
    0x6976,  # mask 7
]


def _gf_mul(x: int, y: int) -> int:
    """Multiply two numbers in GF(256) with primitive polynomial 0x11D."""
    z = 0
    for i in range(7, -1, -1):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        if (y >> i) & 1:
            z ^= x
    return z


def _rs_generator_poly(degree: int) -> list:
    poly = [1]
    root = 1
    for _ in range(degree):
        next_poly = [0] * (len(poly) + 1)
        for i, coeff in enumerate(poly):
            next_poly[i] ^= coeff
            next_poly[i + 1] ^= _gf_mul(coeff, root)
        poly = next_poly
        root = _gf_mul(root, 2)
    return poly


def _rs_encode(data: list, ec_count: int) -> list:
    gen = _rs_generator_poly(ec_count)
    rem = [0] * ec_count
    for byte in data:
        factor = byte ^ rem[0]
        rem = rem[1:] + [0]
        for i in range(ec_count):
            rem[i] ^= _gf_mul(gen[i + 1], factor)
    return rem


def _select_version(byte_len: int) -> int:
    for version, (_, total_dc, _, _, _) in _VERSION_TABLE.items():
        # Byte mode header: 4 bits mode + 8 bits length = 12 bits; max bytes = total_dc - 2
        if byte_len <= total_dc - 2:
            return version
    raise ValueError(f"Payload too long ({byte_len} bytes); max 134 bytes supported")


def _encode_data_codewords(payload: bytes, version: int) -> list:
    _, total_dc, _, _, _ = _VERSION_TABLE[version]
    bits = []

    def append_bits(val: int, length: int):
        for i in range(length - 1, -1, -1):
            bits.append((val >> i) & 1)

    # Byte mode indicator = 0100
    append_bits(0b0100, 4)
    # Character count indicator (8 bits for versions 1-9)
    append_bits(len(payload), 8)
    for b in payload:
        append_bits(b, 8)

    # Terminator (up to 4 zero bits)
    max_bits = total_dc * 8
    terminator = min(4, max_bits - len(bits))
    append_bits(0, terminator)

    # Pad to byte boundary
    while len(bits) % 8 != 0:
        bits.append(0)

    # Convert to bytes
    codewords = []
    for i in range(0, len(bits), 8):
        byte = 0
        for b in bits[i : i + 8]:
            byte = (byte << 1) | b
        codewords.append(byte)

    # Pad bytes alternating 0xEC, 0x11
    pad_bytes = (0xEC, 0x11)
    idx = 0
    while len(codewords) < total_dc:
        codewords.append(pad_bytes[idx % 2])
        idx += 1

    return codewords


def _interleave_blocks(data_cw: list, version: int) -> list:
    _, total_dc, ec_per_block, num_blocks, _ = _VERSION_TABLE[version]
    block_size = total_dc // num_blocks
    data_blocks = []
    ec_blocks = []
    offset = 0
    for _ in range(num_blocks):
        block = data_cw[offset : offset + block_size]
        offset += block_size
        data_blocks.append(block)
        ec_blocks.append(_rs_encode(block, ec_per_block))

    result = []
    for i in range(block_size):
        for blk in data_blocks:
            result.append(blk[i])
    for i in range(ec_per_block):
        for ec in ec_blocks:
            result.append(ec[i])
    return result


def _make_function_matrix(version: int):
    size, _, _, _, align = _VERSION_TABLE[version]
    grid = [[0] * size for _ in range(size)]
    is_func = [[False] * size for _ in range(size)]

    def set_func(r: int, c: int, val: int):
        if 0 <= r < size and 0 <= c < size:
            grid[r][c] = val
            is_func[r][c] = True

    # Finder patterns + separators
    for top, left in ((0, 0), (0, size - 7), (size - 7, 0)):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = top + dr, left + dc
                if 0 <= r < size and 0 <= c < size:
                    in_outer = 0 <= dr <= 6 and 0 <= dc <= 6
                    on_border = dr in (0, 6) or dc in (0, 6)
                    in_center = 2 <= dr <= 4 and 2 <= dc <= 4
                    set_func(r, c, 1 if (in_outer and (on_border or in_center)) else 0)

    # Timing patterns
    for i in range(size):
        if not is_func[6][i]:
            set_func(6, i, 1 if i % 2 == 0 else 0)
        if not is_func[i][6]:
            set_func(i, 6, 1 if i % 2 == 0 else 0)

    # Alignment patterns
    for r_center in align:
        for c_center in align:
            if is_func[r_center][c_center]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    val = 1 if max(abs(dr), abs(dc)) != 1 else 0
                    set_func(r_center + dr, c_center + dc, val)

    # Dark module
    set_func(4 * version + 9, 8, 1)

    # Reserve format info cells
    for i in range(9):
        if i != 6:
            is_func[8][i] = True
            is_func[i][8] = True
    for i in range(8):
        is_func[8][size - 1 - i] = True
        is_func[size - 1 - i][8] = True

    return grid, is_func


def _place_codewords(grid: list, is_func: list, codewords: list):
    size = len(grid)
    bit_idx = 0
    total_bits = len(codewords) * 8
    upward = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for row in rows:
            for c in (col, col - 1):
                if not is_func[row][c]:
                    if bit_idx < total_bits:
                        bit = (codewords[bit_idx >> 3] >> (7 - (bit_idx & 7))) & 1
                        bit_idx += 1
                    else:
                        bit = 0
                    grid[row][c] = bit
        upward = not upward
        col -= 2


def _apply_mask(grid: list, is_func: list, mask_id: int) -> list:
    size = len(grid)
    out = [row[:] for row in grid]
    for r in range(size):
        for c in range(size):
            if is_func[r][c]:
                continue
            if mask_id == 0:
                cond = (r + c) % 2 == 0
            elif mask_id == 1:
                cond = r % 2 == 0
            elif mask_id == 2:
                cond = c % 3 == 0
            elif mask_id == 3:
                cond = (r + c) % 3 == 0
            elif mask_id == 4:
                cond = (r // 2 + c // 3) % 2 == 0
            elif mask_id == 5:
                cond = (r * c) % 2 + (r * c) % 3 == 0
            elif mask_id == 6:
                cond = ((r * c) % 2 + (r * c) % 3) % 2 == 0
            else:
                cond = ((r + c) % 2 + (r * c) % 3) % 2 == 0
            if cond:
                out[r][c] ^= 1
    return out


def _write_format_info(grid: list, mask_id: int):
    size = len(grid)
    bits = _FORMAT_BITS_L[mask_id]

    # Top-left around finder
    coords_a = [
        (8, 0), (8, 1), (8, 2), (8, 3), (8, 4), (8, 5), (8, 7), (8, 8),
        (7, 8), (5, 8), (4, 8), (3, 8), (2, 8), (1, 8), (0, 8),
    ]
    # Split across top-right and bottom-left
    coords_b = [
        (size - 1, 8), (size - 2, 8), (size - 3, 8), (size - 4, 8),
        (size - 5, 8), (size - 6, 8), (size - 7, 8),
        (8, size - 8), (8, size - 7), (8, size - 6), (8, size - 5),
        (8, size - 4), (8, size - 3), (8, size - 2), (8, size - 1),
    ]
    for i in range(15):
        bit = (bits >> (14 - i)) & 1
        r1, c1 = coords_a[i]
        r2, c2 = coords_b[i]
        grid[r1][c1] = bit
        grid[r2][c2] = bit


def _penalty_score(grid: list) -> int:
    size = len(grid)
    penalty = 0

    # Rule 1: 5+ consecutive same-colored modules in row/col
    for line in grid:
        run = 1
        for i in range(1, size):
            if line[i] == line[i - 1]:
                run += 1
                if run == 5:
                    penalty += 3
                elif run > 5:
                    penalty += 1
            else:
                run = 1
    for c in range(size):
        run = 1
        for r in range(1, size):
            if grid[r][c] == grid[r - 1][c]:
                run += 1
                if run == 5:
                    penalty += 3
                elif run > 5:
                    penalty += 1
            else:
                run = 1

    # Rule 2: 2x2 blocks
    for r in range(size - 1):
        for c in range(size - 1):
            v = grid[r][c]
            if v == grid[r][c + 1] == grid[r + 1][c] == grid[r + 1][c + 1]:
                penalty += 3

    return penalty


def make_qr_matrix(text: str) -> list:
    """Return a 2D list of 0 (white) and 1 (black) representing the QR code."""
    payload = text.encode("utf-8")
    version = _select_version(len(payload))
    data_cw = _encode_data_codewords(payload, version)
    all_cw = _interleave_blocks(data_cw, version)

    base_grid, is_func = _make_function_matrix(version)
    _place_codewords(base_grid, is_func, all_cw)

    best_grid = None
    best_score = 10**9
    for mask_id in range(8):
        masked = _apply_mask(base_grid, is_func, mask_id)
        _write_format_info(masked, mask_id)
        score = _penalty_score(masked)
        if score < best_score:
            best_score = score
            best_grid = masked

    return best_grid


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    chunk = chunk_type + data
    return struct.pack("!I", len(data)) + chunk + struct.pack("!I", zlib.crc32(chunk) & 0xFFFFFFFF)


def save_qr_png(text: str, filepath: str, scale: int = 8, border: int = 4) -> str:
    """Generate a crisp black-and-white QR PNG file using only Python stdlib."""
    matrix = make_qr_matrix(text)
    modules = len(matrix)
    total_modules = modules + 2 * border
    img_size = total_modules * scale

    # Build grayscale 8-bit PNG scanlines (filter byte 0 + row pixels)
    raw = bytearray()
    white_row = bytes([0]) + bytes([255] * img_size)

    for _ in range(border * scale):
        raw.extend(white_row)

    for row in matrix:
        line = bytearray([0])
        line.extend([255] * (border * scale))
        for cell in row:
            px = 0 if cell else 255
            line.extend([px] * scale)
        line.extend([255] * (border * scale))
        for _ in range(scale):
            raw.extend(line)

    for _ in range(border * scale):
        raw.extend(white_row)

    ihdr = struct.pack("!IIBBBBB", img_size, img_size, 8, 0, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=6)

    png_bytes = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )

    with open(filepath, "wb") as f:
        f.write(png_bytes)
    return filepath

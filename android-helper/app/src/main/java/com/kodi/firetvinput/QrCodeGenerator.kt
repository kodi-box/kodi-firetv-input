package com.kodi.firetvinput

import android.graphics.Bitmap
import android.graphics.Color

/**
 * Pure-Kotlin QR Code generator (ISO/IEC 18004, Byte Mode, EC Level L, Versions 1-6).
 * Zero external library dependencies so the Fire TV helper APK stays tiny (~50 KB).
 */
object QrCodeGenerator {

    private data class VersionInfo(
        val size: Int,
        val totalDataCodewords: Int,
        val ecPerBlock: Int,
        val numBlocks: Int,
        val alignmentCenters: IntArray
    )

    private val versionTable = mapOf(
        1 to VersionInfo(21, 19, 7, 1, intArrayOf()),
        2 to VersionInfo(25, 34, 10, 1, intArrayOf(6, 18)),
        3 to VersionInfo(29, 55, 15, 1, intArrayOf(6, 22)),
        4 to VersionInfo(33, 80, 20, 1, intArrayOf(6, 26)),
        5 to VersionInfo(37, 108, 26, 1, intArrayOf(6, 30)),
        6 to VersionInfo(41, 136, 18, 2, intArrayOf(6, 34))
    )

    private val formatBitsL = intArrayOf(
        0x77C4, 0x72F3, 0x7DAA, 0x789D,
        0x662F, 0x6318, 0x6C41, 0x6976
    )

    fun createBitmap(text: String, scale: Int = 8, border: Int = 2): Bitmap {
        val matrix = encode(text)
        val modules = matrix.size
        val total = modules + border * 2
        val imgSize = total * scale
        val pixels = IntArray(imgSize * imgSize) { Color.WHITE }

        for (r in 0 until modules) {
            for (c in 0 until modules) {
                if (matrix[r][c] == 1) {
                    val yStart = (r + border) * scale
                    val xStart = (c + border) * scale
                    for (dy in 0 until scale) {
                        val rowOffset = (yStart + dy) * imgSize + xStart
                        for (dx in 0 until scale) {
                            pixels[rowOffset + dx] = Color.BLACK
                        }
                    }
                }
            }
        }
        return Bitmap.createBitmap(pixels, imgSize, imgSize, Bitmap.Config.ARGB_8888)
    }

    private fun gfMul(x: Int, y: Int): Int {
        var z = 0
        for (i in 7 downTo 0) {
            z = (z shl 1) xor ((z ushr 7) * 0x11D)
            if (((y ushr i) and 1) != 0) {
                z = z xor x
            }
        }
        return z
    }

    private fun rsGeneratorPoly(degree: Int): IntArray {
        var poly = intArrayOf(1)
        var root = 1
        repeat(degree) {
            val next = IntArray(poly.size + 1)
            for (i in poly.indices) {
                next[i] = next[i] xor poly[i]
                next[i + 1] = next[i + 1] xor gfMul(poly[i], root)
            }
            poly = next
            root = gfMul(root, 2)
        }
        return poly
    }

    private fun rsEncode(data: IntArray, ecCount: Int): IntArray {
        val gen = rsGeneratorPoly(ecCount)
        val rem = IntArray(ecCount)
        for (b in data) {
            val factor = b xor rem[0]
            for (i in 0 until ecCount - 1) {
                rem[i] = rem[i + 1]
            }
            rem[ecCount - 1] = 0
            for (i in 0 until ecCount) {
                rem[i] = rem[i] xor gfMul(gen[i + 1], factor)
            }
        }
        return rem
    }

    private fun selectVersion(byteLen: Int): Int {
        for (v in 1..6) {
            val info = versionTable[v]!!
            if (byteLen <= info.totalDataCodewords - 2) return v
        }
        throw IllegalArgumentException("QR payload too long: $byteLen bytes")
    }

    private fun encode(text: String): Array<IntArray> {
        val payload = text.toByteArray(Charsets.UTF_8)
        val version = selectVersion(payload.size)
        val info = versionTable[version]!!

        val bits = ArrayList<Int>(info.totalDataCodewords * 8)
        fun appendBits(value: Int, length: Int) {
            for (i in length - 1 downTo 0) {
                bits.add((value ushr i) and 1)
            }
        }

        appendBits(0b0100, 4)
        appendBits(payload.size, 8)
        for (b in payload) {
            appendBits(b.toInt() and 0xFF, 8)
        }

        val maxBits = info.totalDataCodewords * 8
        appendBits(0, minOf(4, maxBits - bits.size))
        while (bits.size % 8 != 0) bits.add(0)

        val dataCw = IntArray(info.totalDataCodewords)
        val numDataBytes = bits.size / 8
        for (i in 0 until numDataBytes) {
            var v = 0
            for (j in 0 until 8) {
                v = (v shl 1) or bits[i * 8 + j]
            }
            dataCw[i] = v
        }
        val pad = intArrayOf(0xEC, 0x11)
        var padIdx = 0
        for (i in numDataBytes until info.totalDataCodewords) {
            dataCw[i] = pad[padIdx % 2]
            padIdx++
        }

        val blockSize = info.totalDataCodewords / info.numBlocks
        val dataBlocks = Array(info.numBlocks) { b ->
            dataCw.copyOfRange(b * blockSize, (b + 1) * blockSize)
        }
        val ecBlocks = Array(info.numBlocks) { b ->
            rsEncode(dataBlocks[b], info.ecPerBlock)
        }

        val allCw = ArrayList<Int>(info.totalDataCodewords + info.numBlocks * info.ecPerBlock)
        for (i in 0 until blockSize) {
            for (b in 0 until info.numBlocks) allCw.add(dataBlocks[b][i])
        }
        for (i in 0 until info.ecPerBlock) {
            for (b in 0 until info.numBlocks) allCw.add(ecBlocks[b][i])
        }

        val size = info.size
        val baseGrid = Array(size) { IntArray(size) }
        val isFunc = Array(size) { BooleanArray(size) }

        fun setFunc(r: Int, c: Int, v: Int) {
            if (r in 0 until size && c in 0 until size) {
                baseGrid[r][c] = v
                isFunc[r][c] = true
            }
        }

        val finders = arrayOf(0 to 0, 0 to (size - 7), (size - 7) to 0)
        for ((top, left) in finders) {
            for (dr in -1..7) {
                for (dc in -1..7) {
                    val r = top + dr
                    val c = left + dc
                    if (r in 0 until size && c in 0 until size) {
                        val inOuter = dr in 0..6 && dc in 0..6
                        val onBorder = dr == 0 || dr == 6 || dc == 0 || dc == 6
                        val inCenter = dr in 2..4 && dc in 2..4
                        setFunc(r, c, if (inOuter && (onBorder || inCenter)) 1 else 0)
                    }
                }
            }
        }

        for (i in 0 until size) {
            if (!isFunc[6][i]) setFunc(6, i, if (i % 2 == 0) 1 else 0)
            if (!isFunc[i][6]) setFunc(i, 6, if (i % 2 == 0) 1 else 0)
        }

        for (rc in info.alignmentCenters) {
            for (cc in info.alignmentCenters) {
                if (isFunc[rc][cc]) continue
                for (dr in -2..2) {
                    for (dc in -2..2) {
                        val v = if (maxOf(kotlin.math.abs(dr), kotlin.math.abs(dc)) != 1) 1 else 0
                        setFunc(rc + dr, cc + dc, v)
                    }
                }
            }
        }

        setFunc(4 * version + 9, 8, 1)

        for (i in 0..8) {
            if (i != 6) {
                isFunc[8][i] = true
                isFunc[i][8] = true
            }
        }
        for (i in 0..7) {
            isFunc[8][size - 1 - i] = true
            isFunc[size - 1 - i][8] = true
        }

        var bitIdx = 0
        val totalBits = allCw.size * 8
        var upward = true
        var col = size - 1
        while (col > 0) {
            if (col == 6) col--
            val rows = if (upward) (size - 1 downTo 0) else (0 until size)
            for (row in rows) {
                for (c in intArrayOf(col, col - 1)) {
                    if (!isFunc[row][c]) {
                        val bit = if (bitIdx < totalBits) {
                            (allCw[bitIdx ushr 3] ushr (7 - (bitIdx and 7))) and 1
                        } else {
                            0
                        }
                        bitIdx++
                        baseGrid[row][c] = bit
                    }
                }
            }
            upward = !upward
            col -= 2
        }

        var bestGrid = baseGrid
        var bestScore = Int.MAX_VALUE
        for (maskId in 0..7) {
            val masked = Array(size) { r -> baseGrid[r].copyOf() }
            for (r in 0 until size) {
                for (c in 0 until size) {
                    if (isFunc[r][c]) continue
                    val flip = when (maskId) {
                        0 -> (r + c) % 2 == 0
                        1 -> r % 2 == 0
                        2 -> c % 3 == 0
                        3 -> (r + c) % 3 == 0
                        4 -> (r / 2 + c / 3) % 2 == 0
                        5 -> (r * c) % 2 + (r * c) % 3 == 0
                        6 -> ((r * c) % 2 + (r * c) % 3) % 2 == 0
                        else -> ((r + c) % 2 + (r * c) % 3) % 2 == 0
                    }
                    if (flip) masked[r][c] = masked[r][c] xor 1
                }
            }
            writeFormatInfo(masked, maskId)
            val score = penaltyScore(masked)
            if (score < bestScore) {
                bestScore = score
                bestGrid = masked
            }
        }
        return bestGrid
    }

    private fun writeFormatInfo(grid: Array<IntArray>, maskId: Int) {
        val size = grid.size
        val bits = formatBitsL[maskId]
        val coordsA = arrayOf(
            8 to 0, 8 to 1, 8 to 2, 8 to 3, 8 to 4, 8 to 5, 8 to 7, 8 to 8,
            7 to 8, 5 to 8, 4 to 8, 3 to 8, 2 to 8, 1 to 8, 0 to 8
        )
        val coordsB = arrayOf(
            (size - 1) to 8, (size - 2) to 8, (size - 3) to 8, (size - 4) to 8,
            (size - 5) to 8, (size - 6) to 8, (size - 7) to 8,
            8 to (size - 8), 8 to (size - 7), 8 to (size - 6), 8 to (size - 5),
            8 to (size - 4), 8 to (size - 3), 8 to (size - 2), 8 to (size - 1)
        )
        for (i in 0 until 15) {
            val bit = (bits ushr (14 - i)) and 1
            grid[coordsA[i].first][coordsA[i].second] = bit
            grid[coordsB[i].first][coordsB[i].second] = bit
        }
    }

    private fun penaltyScore(grid: Array<IntArray>): Int {
        val size = grid.size
        var penalty = 0
        for (r in 0 until size) {
            var run = 1
            for (c in 1 until size) {
                if (grid[r][c] == grid[r][c - 1]) {
                    run++
                    if (run == 5) penalty += 3 else if (run > 5) penalty++
                } else run = 1
            }
        }
        for (c in 0 until size) {
            var run = 1
            for (r in 1 until size) {
                if (grid[r][c] == grid[r - 1][c]) {
                    run++
                    if (run == 5) penalty += 3 else if (run > 5) penalty++
                } else run = 1
            }
        }
        for (r in 0 until size - 1) {
            for (c in 0 until size - 1) {
                val v = grid[r][c]
                if (v == grid[r][c + 1] && v == grid[r + 1][c] && v == grid[r + 1][c + 1]) {
                    penalty += 3
                }
            }
        }
        return penalty
    }
}

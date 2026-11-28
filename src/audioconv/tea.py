# -*- coding: utf-8 -*-
"""Tencent TEA (16 轮循环, 大端) 与 CBC 式链式解密。

移植自 OpenConverter src/decoders/kgg/ekey.js 与 src/decoders/qmc.js
(两者算法一致: TEA_CYCLES=16 / rounds=32)。
"""
import struct

DELTA = 0x9E3779B9
MASK32 = 0xFFFFFFFF
CYCLES = 16


def tea_decrypt_block(block: bytes, key: bytes) -> bytes:
    """解密单个 8 字节 TEA 块 (大端, 16 轮循环)。key 必须 16 字节。"""
    k0, k1, k2, k3 = struct.unpack('>4I', key)
    v0, v1 = struct.unpack('>2I', block)
    total = (DELTA * CYCLES) & MASK32
    for _ in range(CYCLES):
        v1 = (v1 - ((((v0 << 4) & MASK32) + k2) ^ ((v0 + total) & MASK32) ^ ((v0 >> 5) + k3))) & MASK32
        v0 = (v0 - ((((v1 << 4) & MASK32) + k0) ^ ((v1 + total) & MASK32) ^ ((v1 >> 5) + k1))) & MASK32
        total = (total - DELTA) & MASK32
    return struct.pack('>2I', v0, v1)


def tea_encrypt_block(block: bytes, key: bytes) -> bytes:
    """加密单个 8 字节 TEA 块 (仅测试/构造样本用)。"""
    k0, k1, k2, k3 = struct.unpack('>4I', key)
    v0, v1 = struct.unpack('>2I', block)
    total = 0
    for _ in range(CYCLES):
        total = (total + DELTA) & MASK32
        v0 = (v0 + ((((v1 << 4) & MASK32) + k0) ^ ((v1 + total) & MASK32) ^ ((v1 >> 5) + k1))) & MASK32
        v1 = (v1 + ((((v0 << 4) & MASK32) + k2) ^ ((v0 + total) & MASK32) ^ ((v0 >> 5) + k3))) & MASK32
    return struct.pack('>2I', v0, v1)


def decrypt_tencent_tea(data: bytes, key: bytes) -> bytes:
    """腾讯 TEA CBC 式解密。

    布局: 首块单独解密 -> byte0 低 3 位 = padding -> 跳过 1+pad -> 跳过 2 字节 salt
    -> 输出 (len-1-pad-2-7) 字节 (每字节 XOR 前一密文块) -> 7 个零字节校验。
    """
    n = len(data)
    if n < 16:
        raise ValueError('Tencent TEA ciphertext is too short')
    if n % 8 != 0:
        raise ValueError('Tencent TEA ciphertext is not block aligned')
    if len(key) != 16:
        raise ValueError('Tencent TEA key must be 16 bytes')

    decrypted = tea_decrypt_block(data[0:8], key)
    padding = decrypted[0] & 0x07
    out_len = n - 1 - padding - 2 - 7
    if out_len < 0:
        raise ValueError('Tencent TEA padding is invalid')

    out = bytearray(out_len)
    prev_cipher = bytes(8)          # previousCipher, 初始为零块
    cur_cipher = data[0:8]          # currentCipher
    in_off = 8
    dec_off = 1 + padding
    produced = 0
    salt_left = 2
    zero_left = 7

    while salt_left or produced < out_len or zero_left:
        if dec_off == 8:
            if in_off + 8 > n:
                raise ValueError('Tencent TEA ciphertext is truncated')
            prev_cipher = cur_cipher
            cur_cipher = data[in_off:in_off + 8]
            mixed = bytes(a ^ b for a, b in zip(decrypted, cur_cipher))
            decrypted = tea_decrypt_block(mixed, key)
            in_off += 8
            dec_off = 0
        if salt_left:
            salt_left -= 1
        elif produced < out_len:
            out[produced] = decrypted[dec_off] ^ prev_cipher[dec_off]
            produced += 1
        else:
            if (decrypted[dec_off] ^ prev_cipher[dec_off]) != 0:
                raise ValueError('Tencent TEA zero padding is invalid')
            zero_left -= 1
        dec_off += 1

    return bytes(out)


def encrypt_tencent_tea(data: bytes, key: bytes) -> bytes:
    """decrypt_tencent_tea 的逆运算 (仅测试/构造样本用)。

    由解密关系推导:
      decrypted_0 = TEA_dec(cipher_0)
      decrypted_i = TEA_dec(decrypted_{i-1} ^ cipher_i)   (i >= 1)
      plain_i     = decrypted_i ^ cipher_{i-1}            (cipher_{-1} = 0)
    反过来:
      decrypted_i = plain_i ^ cipher_{i-1}
      cipher_i    = TEA_enc(decrypted_i) ^ decrypted_{i-1}
    """
    import os
    pad = (-(len(data) + 1 + 2 + 7)) % 8      # 0..7, 首字节低 3 位
    plain = bytes([pad]) + os.urandom(pad) + os.urandom(2) + data + bytes(7)

    out = bytearray(len(plain))
    prev_cipher = bytes(8)
    prev_dec = bytes(8)
    for i in range(0, len(plain), 8):
        dec_i = bytes(a ^ b for a, b in zip(plain[i:i + 8], prev_cipher))
        enc_i = tea_encrypt_block(dec_i, key)
        cipher_i = bytes(a ^ b for a, b in zip(enc_i, prev_dec))
        out[i:i + 8] = cipher_i
        prev_cipher = cipher_i
        prev_dec = dec_i
    return bytes(out)

/* Viper Ultimate (007B/007A, v1.07.00_r1 Dev2, nRF52840 + PAW3399) combined 0B:86 livehook + replay.
 * Placed at 0x00041080 (appended cleanly after Dev2FWLine end 0x00041060).
 * Offline Unicorn simulation only. No hardware/flashing claims.
 */
#include <stdint.h>

#define PKT_BUF          ((volatile uint8_t *)0x200038F8u)
#define PERSIST_RAM_BASE ((volatile uint32_t *)0x2003F000u)
#define PERSIST_MAGIC1   0x56554C54u /* "VULT" */
#define PERSIST_MAGIC2   0xA9AAB3ABu /* ~PERSIST_MAGIC1 */
#define PERSIST_MAX      16u

typedef void (*void_fn)(void);
typedef uint32_t (*spi_read_fn)(uint32_t reg);
typedef void (*spi_write_fn)(uint32_t reg, uint32_t val);

#define STOCK_0B_HANDLER ((void_fn)0x00038949u)
#define STOCK_SPI_READ   ((spi_read_fn)0x0003C5FDu)
#define STOCK_SPI_WRITE  ((spi_write_fn)0x0003C655u)

__attribute__((noinline))
static uint32_t persist_cnt(volatile uint32_t *ram) {
    return (ram[0] == PERSIST_MAGIC1 && ram[1] == PERSIST_MAGIC2 && ram[2] <= PERSIST_MAX) ? ram[2] : 0u;
}

__attribute__((noinline))
static uint8_t spi_op(uint8_t bank, uint8_t reg, uint8_t val, uint32_t mode) {
    /* mode: 0=write, 1=read, 2=replay(with 0D:48 bit0 RMW) */
    if (bank) STOCK_SPI_WRITE(0x7Fu, bank);
    if (mode == 1u) {
        val = (uint8_t)STOCK_SPI_READ(reg);
    } else {
        if (mode == 2u && bank == 0x0Du && reg == 0x48u) {
            val = (uint8_t)(((uint8_t)STOCK_SPI_READ(reg) & 0xFEu) | (val & 0x01u));
        }
        STOCK_SPI_WRITE(reg, val);
        if (mode == 0u) val = (uint8_t)STOCK_SPI_READ(reg);
    }
    if (bank) STOCK_SPI_WRITE(0x7Fu, 0u);
    return val;
}

__attribute__((section(".text.overlay")))
void overlay(void) {
    volatile uint8_t *pkt = PKT_BUF;
    if (pkt[6] != 0x0Bu || pkt[7] != 0x86u) {
        STOCK_0B_HANDLER();
        return;
    }

    uint8_t op = pkt[8], bank = pkt[9], reg = pkt[10], val = pkt[11];
    if (op == 0x1Fu && pkt[5] >= 17u) {
        static const uint8_t e[16] = {0x09u,0x03u,0x5Bu,0x6Du,0x2Bu,0x33u,0x37u,0x35u,0x29u,0x3Bu,0x31u,0x2Fu,0x23u,0x2Fu,0xD9u,0x66u};
        pkt[8] = 0xAAu;
        for (uint32_t i = 0u; i < 16u; ++i) pkt[9u + i] = (uint8_t)(e[i] ^ 0x5Au);
        return;
    }
    if (pkt[5] != 4u || (uint8_t)(op - 1u) > 3u) {
        pkt[0] = 5u;
        return;
    }

    volatile uint32_t *ram = PERSIST_RAM_BASE;
    if (op >= 3u) {
        uint8_t out = 0u;
        if (op == 3u) {
            ram[2] = 0u;
            __asm__ volatile("" ::: "memory");
            ram[0] = PERSIST_MAGIC1;
            ram[1] = PERSIST_MAGIC2;
        } else {
            out = (uint8_t)persist_cnt(ram);
        }
        pkt[8] = 0xAAu; pkt[9] = 0u; pkt[10] = 0u; pkt[11] = out;
        return;
    }

    if (bank > 0x18u || reg >= 0x7Fu || (op == 2u && val != 0u)) {
        pkt[0] = 5u;
        return;
    }

    if (op == 1u) {
        uint32_t key = ((uint32_t)bank << 16) | ((uint32_t)reg << 8);
        uint32_t cnt = persist_cnt(ram), slot = cnt;
        for (uint32_t i = 0u; i < cnt; i++) {
            if ((ram[3u + i] & 0xFFFF00u) == key) { slot = i; break; }
        }
        if (slot >= PERSIST_MAX) {
            pkt[0] = 3u; pkt[8] = 0xEEu;
            return;
        }
        uint8_t rb = spi_op(bank, reg, val, 0u);
        if (rb != val) {
            pkt[0] = 3u; pkt[8] = 0xDDu;
            return;
        }
        ram[3u + slot] = key | (uint32_t)val;
        if (slot == cnt) ram[2] = cnt + 1u;
        __asm__ volatile("" ::: "memory");
        ram[0] = PERSIST_MAGIC1;
        ram[1] = PERSIST_MAGIC2;
        val = rb;
    } else {
        val = spi_op(bank, reg, 0u, 1u);
    }
    pkt[8] = 0xAAu; pkt[9] = bank; pkt[10] = reg; pkt[11] = val;
}

__attribute__((section(".text.replay")))
void post_mode_tail(uint32_t tail_reg, uint32_t tail_val) {
    STOCK_SPI_WRITE(tail_reg, tail_val);
    volatile uint32_t *ram = PERSIST_RAM_BASE;
    uint32_t cnt = persist_cnt(ram);
    for (uint32_t i = 0u; i < cnt; i++) {
        uint32_t e = ram[3u + i];
        uint8_t bank = (uint8_t)(e >> 16), reg = (uint8_t)(e >> 8);
        if (bank <= 0x18u && reg < 0x7Fu) {
            spi_op(bank, reg, (uint8_t)e, 2u);
        }
    }
}

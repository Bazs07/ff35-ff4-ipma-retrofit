/* V3B (N1BT-14F397-AZ) = V3A + lane display, LCA switch, hands-on request. The LCA law (lca_v3b_step) and every other frame
 * are unchanged.
 *   1. 0x0A5 LdwActvStats / LkaActvStats speak the stock Mk3.5 camera's language (measured on 34 car logs + one AU drive):
 *        LKA off (7,7); LCA steering (0,6); else by the lines the EyeQ rates good: both (0,0), left only (5,5), right only (3,3),
 *        none or below the speed gate (7,7). LkaActvStats stays 7 while the PSCM is not available and for 600 ms after LCA;
 *        LCA is always left through (x,7): (0,7) for 200 ms when no line code follows or LKA was switched off.
 *        Warning (2/4) and aid (2/4) codes are never sent: the camera's own LKA/LDW requests are only mirrored in debug page 12.
 *      0x1B5 b0/b1: speed gate bits as stock (also with LKA off), b0[1:0] / b1[6:5] = left / right line seen; while the shim
 *        steers always 0D A0 (stock shows the gate open and both lines in every LCA frame).
 *   2. LCA switch: IPC request level 0x0C8 b4.3, state echoed on 0x1B5 b4.4. Off: 0x0A5 never mode 6, 0x417 "unavailable",
 *      LKA display unaffected. Switch protocol for LKA (b4.1) and LCA:
 *        - ignition start at standstill (< 2 km/h, or no speed frame within 200 ms): both ON and the shim is the master (stock:
 *          the camera asserts ON, the IPC copies the echo) until the IPC level has agreed for two frames after an echo was
 *          sent (earliest 300 ms after it), at most 0.6 s after the first echo (below the IPC's 2 s button hold; 10 s if
 *          no echo can be sent); then the IPC level is taken;
 *          as the stock camera does, 0x1B5 is the start frame 00 00 01 D4 0A C0 FF FC ("not valid yet", LKA bit 0) for the
 *          first 2.00 s after RUN and the echo proper starts after it; no steering during that time;
 *        - ignition start while moving (the camera was restarted on the road): the IPC level is taken as it is;
 *        - 0x0C8 back after a gap: OFF wins - an OFF level of the IPC is taken with the first frame, an OFF switch stays
 *          OFF as master until the IPC agrees;
 *        - otherwise a level is taken when two consecutive 0x0C8 frames ask for it.
 *      While the shim is the master of a switch it never steers against an IPC level that says OFF.
 *   3. Hands-on request: the camera's LaHandsOff level (FF4 0x3D8 b6[2:1], 1 or 2) goes out on 0x1B5 b2[7:6]
 *      (BCM -> MS 0x265 b1[6:5] -> IPC "Keep hands on steering wheel"), only while the shim steers and 600 ms after it.
 *      0x1B5 is not sent for the first <= 200 ms of a start, until the speed has decided which start case it is.
 *   4. Debug 0x6CB page 12 (every 400 ms, replaces every second page 0): the camera's own 0x3CA / 0x3D8 lane fields and the
 *      shim's lane state. Slot order 0,1,2,4,12,1,8,6,0,1,2,4,12,1,10,6.
 * V3A header follows. */
/* V3A (N1BT-14F397-AY) = V2Z + align_read_c (end of file): a stored camera pitch far from the vehicle row's nominal one
 * (donor car) is not used as the EyeQ start angle. CAN frames are unchanged. V2Z header follows. */
/* V2Z (N1BT-14F397-AX) = V2Y + raw EyeQ lane data in the debug frame 0x6CB. Nothing else changes.
 *   Pages 0 and 1 keep their layout. New even pages: 2 = lane planner output (SPP message 0xA5), 4 / 6 = left / right line from
 *   the road message 0xE0, 8 = its ambiguity / construction / predicted-line flags, 10 = image obstacles, self-calibration and
 *   fault word of the EyeQ (0xA1, 0xE3). One 50 ms carrier, slot order 0,1,2,4,0,1,8,6,0,1,2,4,0,1,10,6 -> pages 0 and 1 every
 *   200 ms, pages 2, 4 and 6 every 400 ms, pages 8 and 10 every 800 ms.
 *   Read-only: the shim only copies the stock receive snapshots, all float conversion is integer code (no FPU in the TX hook). */
/* V2Y (N1BT-14F397-AW) = V2X + 0x417 steering state.
 *   0x417 b2[4:2] is the state of the PSCM's lateral control as the FF4 camera reads it (1 available, 2 in progress, 3 ramp-out).
 *   Up to V2X the shim kept it at 0 ("unavailable"): FUN_001333c0 then sets inhibit bit 0 and FUN_0013596c forces the lane
 *   centering request (0x3D3 lat_rq) to 0, so LCA could never start. Now: 2 while the shim really sends 0x0A5 mode 6,
 *   1 while the Mk3.5 PSCM could accept it, else 0. One 0 during LCA ends it for about 4 s, hence the same conditions as the
 *   mode 6 gate and no extra ones. The value is mirrored in debug 0x6CB page 1 b2[1:0]. */
/* V2X = V2W + three 0x298/0x296 content fixes:
 *   1. 0x298 b5 = the camera's own Driver Alert output (FF4 0x3D8 b5), no longer tied to the headlight zones;
 *   2. "preceding" (0x298 class 06, 0x29A AZ_P) accepts 0x3D7 confidence 2, because the stock code caps it at 2 with the
 *      GGCC C110 configuration this shim sends; in exchange the light zone must match the target in angle AND distance,
 *      since the HCM RAISES the beam for class 06;
 *   3. 0x3D7 TTC raw 126 is the stock "no target" value and is reported as 255 in 0x296. */
/* V2W = V2V + 0x430 AccEnbl_B_RqDrv (b4.3) edge.
 *   Stock FUN_0011bb80/0011e5c6 loads Adaptive(1)/Normal(0) cruise from DE01[4] for 3.0 s after ignition RUN and afterwards
 *   only follows CHANGES of 0x430 b4.3. V2V sent a constant 1, so with DE01[4]=0x60 the camera stayed in Normal cruise
 *   (no lead following, stock-cal LCA locked). V2W sends the opposite level for the first 5 s, then the real choice. */
/* V2X (N1BT-14F397-AV): Focus Mk3.5 firmware for the FF4 IPMA:
 *   - Fixes from V2S 4-way cross-check:
 *     * Opus N1 + N2: subscribe Mk3.5 ABS 0x2D0 (replacing unused 0x218 in CanRxId0[13]) to feed real ABS
 *       AccBrkActv (0x2D0 b6.7) into FF4 RB_213 b5.3 (AccBrkActv_B_Actl) and !brk_actv into RB_213 b7.6
 *       (AccBrkTotTqMn_B_Actl). Prevents FUN_000ea270 1.52 s brake drop-out AND enables smooth re-acceleration!
 *     * Fable 2.00 s U0401-86 (FUN_000e982c): when FF4 0x186 asserts AccCancl/AccDeny (G.ff4_cancel = 1),
 *       drop RB_165 CcStat to 3 (Standby) while forwarding AccCancelRq = 1 on Mk3.5 0x1A8 b1.0.
 *       Healthy ACC (G.ff4_cancel = 0) keeps CcStat = 5 continuously through both braking and propulsion!
 *   - Retains all verified V2S fixes: RB_165 PrplTqMnSat_B_Actl (b5.1=0x02), RB_202 (0x04/0x0C), RB_213 PrkBrk (4/1),
 *     0x250 9-bit AccTargetSpeed, RB_430 odometer preservation + 0x07, get_3d7 lateral distance, 0x0C8 500 ms Mode 7 decay,
 *     acc_gate_open !cc_normal + fresh 0x160, passive FDSM 0x269, cold-boot KL30 silence, Ch1 VIN injection. */
/* The car's VIN is not in this repo: tools/build_v3*.py passes -include private/vin.h (see private/README.md). */
#ifndef K_VIN_BYTES
#define K_VIN_BYTES { 'X','X','X','X','X','X','X','X','X','X','X','X','X','X','X','X','X' }
#endif
#include "ff4_ipma_abi_v3b.h"

__attribute__((section(".gate_state"))) volatile gate_state_t g_gate;
#define G g_gate
void lca_v3b_reset(volatile lca_v2c_state_t *st);
uint32_t lca_v3b_step(volatile lca_v2c_state_t *st, const lca_v2c_in_t *in, uint8_t *out);

/* ======================================================================= tuning constants (ms) */
#define T_IGN_STALE      1000u   /* 0x0C8 older than this = ignition OFF */
#define T_IGN_LCA_DECAY   500u   /* 0x0C8 older than this = force LCA Mode 7 ramp-down before KL30 cut */
#define T_SPD_FRESH       500u
#define T_PCM_FRESH       150u   /* 0x1A0 freshness for ACC "active" */
#define T_2D0_FRESH       250u   /* Mk3.5 ABS 0x2D0 AccBrkActv freshness */
#define T_CCM_ONLINE      400u   /* Ch1 radar presence window */
#define T_SET_FRESH      2000u   /* SYNC3 settings freshness, else defaults (all ON) */
#define T_3EA_FRESH      1500u
#define T_270_FRESH     10000u
#define T_SOD_STALE       250u
#define T_140_FRESH       250u   /* PSCM 0x140 status freshness (20 ms nominal) */
#define T_ZONE_FROZEN    3000u
#define T_SEL_WINDOW     5000u   /* > stock 3.0 s DE01 personality window (cal 0xFEF05050) */
#define T_SEL_HOLD       1000u   /* opposite level is held at least this long before the edge */
#define T_FCW_MAX        3000u
#define T_TSR_URBAN     10000u
#define T_SW_MASTER       600u   /* longest time the shim's LKA / LCA switch state stands against another IPC level, from the first 0x1B5 echo.
                                  * Must stay below the IPC's 2 s button hold, so a press made in that time is still held when it is taken. */
#define T_SW_ECHO_MIN     300u   /* an IPC level only counts as "agrees" this long after the echo went out (measured round trip 66..188 ms) */
#define T_SW_SPD_WAIT     200u   /* ignition start: the IPC levels are passed through until the first speed frame, at most this long */
#define SW_MOVING         200u   /* 2.00 km/h: an ignition start at or above this is a camera restart on the road (the car logs hold no speed
                                  * between 0.01 and 0.49 km/h at standstill) */
#define T_SW_NOECHO     10000u   /* no 0x1B5 echo could be sent for this long: follow the IPC anyway (its level without echo is LKA OFF) */
#define T_ECHO_INIT      2000u   /* standstill ignition start: like the stock camera (4 logged starts: 47 frames, the last 1.97..1.99 s after RUN,
                                  * the first valid one 2.01..2.03 s after it; with the shim's 30 ms period: last 1.97..2.00, first valid 2.00..2.03) the
                                  * 0x1B5 echo says "not valid yet, LKA 0" (00 00 01 D4 0A C0 FF FC) this long after RUN, then the real state.
                                  * The IPC copies the LKA bit of that frame too (FF -> FD within 0.11..0.19 s) and comes back 0.11..0.18 s
                                  * after the first valid echo; its other request bits (LCA, menu settings) do not move. */
#define SW_DEBOUNCE         2u   /* consecutive 0x0C8 frames before a level is taken / counts as agreeing */
#define T_LINE_STALE      500u   /* EyeQ road message counter must move within this */
#define T_LCA_EXIT_HOLD   600u   /* LkaActvStats 7 after mode 6 (stock leaves LCA through x,7; shortest stock re-arm 0.6 s) */
#define T_LCA_EXIT_LDW    200u   /* ... and LdwActvStats 0 that long when no line code follows (stock: 180 ms) */
#define VIS_ON_TICKS       15u   /* 300 ms rated good before a line counts as seen */
#define VIS_OFF_TICKS      10u   /* 200 ms not good before it is dropped */
#define SPD_GATE_ON      3500u   /* stock lane states leave 7 from about 35 km/h ... */
#define SPD_GATE_OFF     3000u   /* ... and return below about 30 km/h */
#define MK35_PED_CORNER_LIGHT 1

/* ======================================================================= low level */
__attribute__((noinline, optimize("no-tree-loop-distribute-patterns")))
void *memset(void *d, int c, unsigned long n) { volatile uint8_t *p = (volatile uint8_t *)d; while (n--) *p++ = (uint8_t)c; return d; }
__attribute__((noinline, optimize("no-tree-loop-distribute-patterns")))
void *memcpy(void *d, const void *s, unsigned long n) { volatile uint8_t *p = (volatile uint8_t *)d; const uint8_t *q = (const uint8_t *)s; while (n--) *p++ = *q++; return d; }

static inline uint32_t age_ms(uint32_t t) { return OS_UPTIME_MS - t; }
static inline uint32_t fresh_ms(uint32_t t, uint32_t lim) { return (t != 0u) && ((OS_UPTIME_MS - t) <= lim); }
static inline void di(void) { __asm__ volatile ("di\n\tsyncp" ::: "memory"); }
static inline void ei_if(uint32_t psw) { if ((psw & 0x20u) == 0u) __asm__ volatile ("ei\n\tsyncp" ::: "memory"); }
static inline int32_t clampi(int32_t v, int32_t lo, int32_t hi) { return (v < lo) ? lo : ((v > hi) ? hi : v); }

static void gate_init(void)
{
    uint32_t psw = stock_get_psw();
    di();
    if (G.magic != GATE_MAGIC) {                 /* RAM sweep leaves 0x00400040 on every reset */
        volatile uint32_t *p = (volatile uint32_t *)&G;
        for (uint32_t i = 0; i < sizeof(G) / 4u; i++) p[i] = 0u;
        G.magic = GATE_MAGIC;
        G.acc_deny = 1u;                         /* PT-02: cold-start ACC deny = 1 below 14 km/h */
        G.ldw_out = 7u; G.lka_out = 7u;          /* nothing sent yet */
        G.line_seq = EYEQ_RX_SEQ(0x1Bu);         /* only a counter that moves from here on counts as a fresh road message */
        uint32_t feic = REG_FEIC, rst = REG_RSTCAUSE, bist = REG_BISTFAIL;
        uint32_t se = REG_SYSERR;
        if (FAULT_REC_MAGIC == 0x11335577u && FAULT_REC_S1 == 0x96C396C3u && FAULT_REC_S2 == 0x96C396C3u && feic == 0u)
            feic = FAULT_REC_FEIC;
        if (feic != 0u || se > 1u || rst == 5u || rst == 6u || bist == 0x33333333u) {
            G.safe_mode = 1u;
            G.fault_feic = feic;
            G.fault_syserr = se;
            G.fault_rst = rst;
            G.fault_bist = bist;
        }
    }
    ei_if(psw);
}

static uint32_t gate_is_active(void)
{
    if (G.magic != GATE_MAGIC) gate_init();
    if (G.safe_mode != 0u) return 0u;
    if (G.grace_done == 0u) {
        if (OS_UPTIME_MS < GATE_GRACE_MS) return 0u;
        G.grace_done = 1u;
    }
    return 1u;
}

/* Identical to the stock "channel not ready" exit of CAN_TxHw: DI-locked busy-slot release, return 0 (not sent). */
static uint32_t suppress_ch0_tx(uint32_t hwbuf)
{
    uint32_t idx = TX_BASE_IDX_TBL[0] + hwbuf;
    uint32_t psw = stock_get_psw();
    di();
    CAN_TX_BUSY_SLOT_TBL[idx] = 0xFFFFu;
    ei_if(psw);
    return 0u;
}

/* Same sequence as stock CAN_TxHw (0x58F62) but with our own ID/payload; never touches CanTxDataPtr[]. */
static uint32_t send_raw_ch0_frame(uint32_t hwbuf, uint32_t tx_handle, uint32_t id, const uint8_t *d)
{
    uint32_t idx = TX_BASE_IDX_TBL[0] + hwbuf;
    uint32_t psw = stock_get_psw();
    uint32_t ok = 0u;
    di();
    if (CAN_TX_BUSY_SLOT_TBL[idx] == (uint16_t)tx_handle && (CAN_CH_STATE_FLAGS[0] & 1u)) {
        RSCAN0_TMID(hwbuf)  = id;
        RSCAN0_TMPTR(hwbuf) = 8u << 28;
        RSCAN0_TMDF0(hwbuf) = (uint32_t)d[0] | ((uint32_t)d[1] << 8) | ((uint32_t)d[2] << 16) | ((uint32_t)d[3] << 24);
        RSCAN0_TMDF1(hwbuf) = (uint32_t)d[4] | ((uint32_t)d[5] << 8) | ((uint32_t)d[6] << 16) | ((uint32_t)d[7] << 24);
        volatile uint8_t *tmc = (volatile uint8_t *)(RSCAN0_TMC_BASE + ((uint32_t)CH_HW_MAP_TBL[0] << 4)
                                + hwbuf - TX_HWBUF_OFF_TBL[0]);
        *tmc |= 1u;
        ok = 1u;
        G.tx_count++;
    } else {
        CAN_TX_BUSY_SLOT_TBL[idx] = 0xFFFFu;
    }
    ei_if(psw);
    return ok;
}

/* read-only snapshot of an FF4 TX payload (stock CanTxDataPtr[h]); returns 0 if the pointer is absent */
static uint32_t rd_tx(uint32_t h, uint8_t *o)
{
    const volatile uint32_t *tbl = CAN_TX_DATA_PTR_TBL;
    __asm__ volatile ("" : "+r"(tbl));
    const volatile uint8_t *p = (const volatile uint8_t *)tbl[h];
    if (p == (const volatile uint8_t *)0) return 0u;
    uint32_t psw = stock_get_psw();
    di();
    for (uint32_t i = 0; i < 8u; i++) o[i] = p[i];
    ei_if(psw);
    return 1u;
}

/* write a whole FF4 RX frame image into the stock RX buffer and run the stock arrival indication (0 ms) */
static void rx_put(volatile uint8_t *buf, const uint8_t *img, uint32_t n, uint32_t handle)
{
    uint32_t psw = stock_get_psw();
    di();
    for (uint32_t i = 0; i < n; i++) buf[i] = img[i];
    IL_RX_PENDING_CH0 = 1u;
    ei_if(psw);
    stock_can_rx_ind(handle);
}

/* ======================================================================= effective SYNC3 settings (defaults = ON) */
static uint8_t set_ahb_on(void)    { return fresh_ms(G.t_030, T_SET_FRESH) ? (uint8_t)((G.set30_b2 >> 7) & 1u) : 1u; }
static uint8_t set_tsr_on(void)    { return fresh_ms(G.t_030, T_SET_FRESH) ? (uint8_t)((G.set30_b4 >> 5) & 1u) : 1u; }
__attribute__((unused)) static uint8_t set_acb_on(void)    { return fresh_ms(G.t_030, T_SET_FRESH) ? (uint8_t)((G.set30_b4 >> 7) & 1u) : 1u; }
__attribute__((unused)) static uint8_t set_pca_on(void)    { return fresh_ms(G.t_030, T_SET_FRESH) ? (uint8_t)((G.set30_b6 >> 1) & 1u) : 1u; }
__attribute__((unused)) static uint8_t set_fcw_sens(void)
{
    if (!fresh_ms(G.t_030, T_SET_FRESH)) return 2u;
    uint8_t v = (uint8_t)((G.set30_b6 >> 3) & 3u);
    return (v == 0u) ? 2u : v;
}
static uint8_t set_drv_alert(void) { return fresh_ms(G.t_c8, T_SET_FRESH) ? G.set_drv_alert : 1u; }
static uint8_t eff_ldw_intns(void)
{
    if (!fresh_ms(G.t_c8, T_SET_FRESH)) return 3u;
    uint8_t v = (uint8_t)((G.c8_b4 >> 4) & 3u);
    return (v == 0u) ? 3u : v;
}

/* ======================================================================= vehicle-state helpers */
/* Unknown ignition (ign_seen == 0) is also OFF -> 0 operational TX on cold boot without 0x0C8 (KL30 quiet) */
static uint32_t ign_is_off(void) { return (G.ign_seen == 0u) || (G.ign_run == 0u) || (age_ms(G.t_c8) > T_IGN_STALE); }
static uint32_t ign_live(void)   { return (G.ign_seen != 0u) && (G.ign_run != 0u) && (age_ms(G.t_c8) <= T_IGN_STALE); }
static uint32_t ccm_online(void) { return (G.ccm_seen != 0u) && fresh_ms(G.t_ch1_ccm, T_CCM_ONLINE) && (G.foreign_acc == 0u); }
static uint32_t horizon_fresh(void) { return (G.h_have != 0u) && fresh_ms(G.t_3ea, T_3EA_FRESH) && ((G.h_flags & 1u) != 0u); }
static uint32_t temp_valid(void) { return fresh_ms(G.t_270, T_270_FRESH) && (G.amb_raw != 0x3FFu); }
static uint32_t snow_temp_ok(void) { return temp_valid() && (G.amb_raw <= 528u); }   /* 0.25 C * 528 - 128 = +4.0 C */

/* ======================================================================= FF4 RX frame builders (Mk3.5 -> FF4, direct) */
static void push_077_092(void)
{
    uint8_t a[4], b[4];
    uint16_t spd = G.spd_0p01;
    a[0] = (uint8_t)(spd >> 8); a[1] = (uint8_t)spd;
    a[2] = (uint8_t)((G.yaw_comp_raw >> 8) & 0x0Fu); a[3] = (uint8_t)G.yaw_comp_raw;
    uint16_t lat = G.lat_invalid ? 8191u : G.lat_raw_ff4;
    uint16_t lng = G.la_invalid ? 8191u : G.la_raw_ff4;
    b[0] = (uint8_t)((lat >> 8) & 0x1Fu); b[1] = (uint8_t)lat;      /* Accel1 = lateral  */
    b[2] = (uint8_t)((lng >> 8) & 0x1Fu); b[3] = (uint8_t)lng;      /* Accel2 = longitudinal */
    rx_put(RB_077, a, 4u, RH_077);
    rx_put(RB_092, b, 4u, RH_092);
}

static void push_213(void)
{
    uint8_t d[8] = {0, 0, 0, 0, 0, 0, 0, 0};
    uint8_t stop_stat = (G.spd_0p01 < 10u) ? 1u : 0u;
    /* CGEA 1.3 PrkBrkStatus: 4=Rear_Caliper_Open (released), 1=Rear_Caliper_Closed (engaged) */
    uint8_t prk = G.park_brake ? 1u : 4u;
    /* V2X: real Mk3.5 ABS 0x2D0 b6.7 (AccBrkActv) -> b5.3 AccBrkActv_B_Actl & b7.6 AccBrkTotTqMn_B_Actl (!brk_actv) */
    uint8_t brk_actv = (uint8_t)(fresh_ms(G.t_2d0, T_2D0_FRESH) && G.acc_brk_actv != 0u);
    d[3] = (uint8_t)(((stop_stat << 3) & 0x18u) | (prk & 7u));
    d[5] = (uint8_t)(((G.last_la_raw >> 8) & 3u) | (brk_actv ? 0x08u : 0x00u));
    d[6] = (uint8_t)G.last_la_raw;
    d[7] = brk_actv ? 0x00u : 0x40u;
    rx_put(RB_213, d, 8u, RH_213);
}

static void push_202(void)
{
    uint8_t d[8] = {0, 0, 0, 0, 0, 0, 0, 0};
    uint16_t spd = G.spd_0p01, ss = G.setspd_raw;
    /* CGEA 1.3 GearRvrse_D_Actl = b0[4:2]: 1=Inactive_confirmed (0x04), 3=Active_confirmed (0x0C) */
    d[0] = G.reverse_gear ? 0x0Cu : 0x04u;
    d[4] = (uint8_t)((G.spd_invalid ? 0x00u : 0x60u) | ((ss >> 8) & 1u));
    d[5] = (uint8_t)ss;
    d[6] = (uint8_t)(spd >> 8); d[7] = (uint8_t)spd;
    rx_put(RB_202, d, 8u, RH_202);
}

static void push_gear_brake(void)
{
    uint8_t g[2], k[6] = {0, 0, 0, 0, 0, 0};
    uint8_t gear_ff4 = G.reverse_gear ? 1u : 3u;                    /* 0=P 1=R 2=N 3=D ; FF4 Gear = b1[4:1] (CRIT-01) */
    uint8_t brk = G.brake_pressed ? 2u : 1u;
    g[0] = 0u; g[1] = (uint8_t)((gear_ff4 & 0x0Fu) << 1);
    /* V2X: CcStat = 5 (Active) when PCM active & !cc_normal & !ff4_cancel (clears FUN_000e982c 2.0s U0401-86);
     * PrplTqMnSat_B_Actl (b5.1=0x02) = 1 when rq==0 (braking/idle) -> prevents FUN_000eb60e U0401-86 */
    uint8_t pcm_en = (uint8_t)(G.pcm_acc_state == 5u && !G.cc_normal && !G.ff4_cancel && fresh_ms(G.t_1a0, T_PCM_FRESH));
    k[0] = (uint8_t)(brk << 4);
    k[1] = pcm_en ? 5u : 3u;
    k[5] = (pcm_en && G.acc_ff4_rq == 0u) ? 0x02u : 0x00u;
    rx_put(RB_230, g, 2u, RH_230);
    rx_put(RB_165, k, 6u, RH_165);
}

static void push_083(void)
{
    uint8_t d[6];
    d[0] = (uint8_t)(((G.turn_signal & 3u) << 4) | (G.wiper_on & 0x0Fu));          /* TurnLghtSwtch b0[5:4] (CRIT-03) */
    d[1] = (uint8_t)(((G.daylight ? 1u : 0u) & 7u) << 5);                          /* LghtAmb_D_Sns: day=1 night=0 */
    d[2] = 0x00u;                                                                  /* b2.4=0 -> DAT_febd0860=3 VALID (clears U0429-86) */
    d[3] = (uint8_t)((G.btn_set_inc << 3) | (G.btn_resume << 1));
    d[4] = (uint8_t)(G.btn_onoff << 7);
    d[5] = 0u;
    rx_put(RB_083, d, 6u, RH_083);
}

static void push_3c3_334(void)
{
    uint8_t a[2], c[7] = {0, 0, 0, 0, 0, 0, 0};
    a[0] = (uint8_t)(G.high_beam_active << 1);
    a[1] = (uint8_t)((G.knob & 3u) << 6);
    rx_put(RB_3C3, a, 2u, RH_3C3);
    /* 0x334 Adaptive_Headlamp_Stat: HeadLghtDrvSide b4.1 = 0 (LHD), AhbStatGfhbFdbk b6[5:4]: 3 = high beam, 1 = low beam */
    c[4] = 0x00u;
    c[6] = (uint8_t)(((G.high_beam_active || G.hb_drum_2e0) ? 3u : 1u) << 4);
    rx_put(RB_334, c, 7u, RH_334);
}

static void push_3b3(void)
{
    uint8_t d[8] = {0, 0, 0, 0, 0, 0, 0, 0};
    if (G.ign_run) { d[0] = 0x40u; d[1] = 0x01u; }                  /* PowerMode 4 = RUN (CRIT-04) */
    else           { d[0] = 0x10u; d[1] = 0x00u; }
    rx_put(RB_3B3, d, 8u, RH_3B3);
}


/* 0x430 b4.3 AccEnbl_B_RqDrv: 1 = Adaptive, 0 = Normal cruise; the stock camera only acts on its edge */
static uint8_t acc_sel_b4(void)
{
    if (G.ign_run == 0u) return 0x00u;                              /* steady level with ignition off */
    uint8_t want = G.cc_normal ? 0u : 1u;
    if (G.sel_armed == 0u) {
        uint32_t e = age_ms(G.t_sel);
        if (want != G.sel_want) {
            G.sel_want = want;
            if (e > T_SEL_WINDOW - T_SEL_HOLD) { e = T_SEL_WINDOW - T_SEL_HOLD; G.t_sel = OS_UPTIME_MS - e; }
        }
        if (e < T_SEL_WINDOW) return want ? 0x00u : 0x08u;
        G.sel_armed = 1u;
    }
    return want ? 0x08u : 0x00u;
}

/* steering needs both switches ON; while the shim is still the master of a switch the IPC level must not ask for OFF either */
static uint32_t steer_enabled(void)
{
    uint8_t m = G.sw_master, c = G.c8_b4;
    if (G.lka_user_on == 0u || G.lca_user_on == 0u || G.sw_wait != 0u || G.echo_init != 0u) return 0u;   /* never before the start case is
                                                                                 * decided, never while the echo still says "not valid" */
    if (((m & 1u) != 0u && (c & 0x02u) == 0u) || ((m & 2u) != 0u && (c & 0x08u) == 0u)) return 0u;
    return 1u;
}

/* PSCM lateral control state for the camera: 0 unavailable, 1 available, 2 in progress (0x0A5 mode 6 is being sent) */
static uint8_t lat_ctl_state(void)
{
    if (!ign_live() || age_ms(G.t_c8) > T_IGN_LCA_DECAY || !steer_enabled()) return 0u;
    if (!fresh_ms(G.t_140, T_140_FRESH) || G.pscm_avail != 3u || G.pscm_deny != 0u) return 0u;
    if (G.spd_invalid != 0u || !fresh_ms(G.t_160, T_SPD_FRESH)) return 0u;
    return (G.lca.active != 0u) ? 2u : 1u;
}

static void push_417(void)
{
    uint8_t d[3] = {0u, 0u, 0u};
    d[2] = (uint8_t)(lat_ctl_state() << 2);
    rx_put(RB_417, d, 3u, RH_417);
}

/* ROM-verified keepalives for IPC/PCM/ABS/PSCM + 0x40A GGCC (clears U0155-00, U0401-86, U2101-64) */
static void push_keepalives(void)
{
    static const uint8_t ggcc[3][8] = {
        { 0xC0u, 0x00u, 0x00u, 0x00u, 0x00u, 0x00u, 0x00u, 0x00u },
        { 0xC1u, 0x10u, 0x00u, 0x10u, 0x40u, 0x20u, 0x80u, 0x00u }, /* 0xC110 GGCC mux -> cStack_60=4, cStack_5f=2, cStack_61=1 (clears U2101-64) */
        { 0xC1u, 0x04u, 0x07u, 0xD0u, 0x00u, 0x00u, 0x00u, 0x00u }
    };
    uint8_t z[8] = {0, 0, 0, 0, 0, 0, 0, 0};
    uint8_t p43a[7] = {0, 0, 0, 0, 0, 0, 0x60u};
    /* Preserve 0x360 odometer bytes in RB_430[1..3] instead of zeroing every 17 ms */
    uint8_t p430[6] = {0x07u, G.odo[0], G.odo[1], G.odo[2], acc_sel_b4(), 0};
    uint8_t p23a[8] = {0x80u, 0x40u, 0x20u, 0x10u, 0x08u, 0x04u, 0x00u, 0x00u}; /* 6x9b=0x100 (<0x1FF VALID, clears U0418-86) */
    uint8_t p167[1] = {0x00u};   /* bits[5:4]=0 (not cranking), enables IPMA+CCM DEM */
    uint16_t amb = temp_valid() ? G.amb_raw : 0x0220u;
    uint8_t p178[8] = {0, 0, 0, 0, 0x0Cu, 0, (uint8_t)((amb >> 8) & 3u), (uint8_t)amb};
    uint8_t p44c[2] = {0, 0x80u};
    uint8_t p216[5] = {0, 0, 0, 0, 0x00u}; /* b4[7:6]=0, b4[1:0]=0 -> VALID (3=fault, clears U0418-86) */
    uint8_t m = G.fdsm_pad;
    G.fdsm_pad = (uint8_t)((m >= 2u) ? 0u : (m + 1u));
    rx_put(RB_40A, ggcc[m], 8u, RH_40A);
    rx_put(RB_3E0, z, 5u, RH_3E0);
    rx_put(RB_43A, p43a, 7u, RH_43A);
    rx_put(RB_430, p430, 6u, RH_430);
    rx_put(RB_23A, p23a, 8u, RH_23A);
    rx_put(RB_167, p167, 1u, RH_167);
    rx_put(RB_178, p178, 8u, RH_178);
    rx_put(RB_200, z, 7u, RH_200);
    rx_put(RB_44C, p44c, 2u, RH_44C);
    rx_put(RB_07D, z, 2u, RH_07D);
    rx_put(RB_216, p216, 5u, RH_216);
    rx_put(RB_41E, z, 1u, RH_41E);
    rx_put(RB_420, z, 7u, RH_420);
    rx_put(RB_4B0, z, 7u, RH_4B0);
}

static void push_438(uint8_t rain)
{
    uint8_t d[7] = {0, 0, 0, 0, 0, 0, 0};
    d[0] = rain ? 0x61u : 0x20u;                                   /* b0.5 = valid bit (CRIT-05) */
    d[6] = (uint8_t)(0x04u | (rain ? 0x08u : 0u));
    rx_put(RB_438, d, 7u, RH_438);
}

/* ======================================================================= BLIS 0x3A2 -> FF4 0x3A6 (SODL) / 0x3A7 (SODR) */
static uint8_t sod_crc8(const uint8_t *b)
{
    uint8_t crc = 0xFFu;
    for (uint32_t i = 0; i < 9u; i++) {
        uint8_t v = (i == 0u) ? 0x03u : ((i == 1u) ? 0xA2u : b[i - 2u]);
        crc ^= v;
        for (uint32_t k = 0; k < 8u; k++) crc = (uint8_t)(((crc & 0x80u) != 0u) ? ((uint8_t)(crc << 1) ^ 0x1Du) : (uint8_t)(crc << 1));
    }
    return (uint8_t)(crc ^ 0xFFu);
}

static uint32_t sod_frame_valid(const uint8_t *b)
{
    return (((uint32_t)b[6] >> 4) == 5u) && (((uint32_t)b[2] ^ (uint32_t)b[1]) == 0xFFu) && ((uint32_t)sod_crc8(b) == (uint32_t)b[7]);
}

static void sod_put(const uint8_t *l, const uint8_t *r)
{
    uint32_t psw = stock_get_psw();
    di();
    for (uint32_t i = 0; i < 7u; i++) { RB_3A6[i] = l[i]; RB_3A7[i] = r[i]; }
    ei_if(psw);
}

static void sod_translate(const uint8_t *b)
{
    uint8_t occL = (uint8_t)((b[3] >> 4) & 1u), occR = (uint8_t)((b[3] >> 5) & 1u), tm = (uint8_t)((b[3] >> 6) & 1u);
    uint8_t selftest = (uint8_t)(occL && occR && G.t_160 != 0u && G.spd_0p01 < 100u);   /* both occupied at standstill = bulb proof-out */
    uint8_t flash = 0u;
    if (tm && !selftest) {
        if (occL && !occR) flash = 1u;
        else if (occR && !occL) flash = 2u;
        else if (occL && occR && (G.turn_signal == 1u || G.turn_signal == 2u)) flash = G.turn_signal;
    }
    uint8_t f[2][7];
    for (uint32_t s = 0; s < 2u; s++) {
        uint8_t occ = (s == 0u) ? occL : occR;
        uint8_t alrt = 0u;
        if (occ) alrt = selftest ? 3u : ((flash == (uint8_t)(s + 1u)) ? 2u : 1u);
        for (uint32_t i = 0; i < 7u; i++) f[s][i] = 0u;
        f[s][1] = (uint8_t)((2u << 5) | (alrt << 1));              /* Sod_D_Stat = 2 (On), status b6 = 0 */
        f[s][5] = (uint8_t)(occ << 1);
    }
    sod_put(f[0], f[1]);
}

static void sod_rx(const uint8_t *b)
{
    if (!sod_frame_valid(b)) { G.sod_bad_cnt++; return; }
    G.sod_valid_cnt++;
    G.t_3a2 = OS_UPTIME_MS;
    G.sod_have = 1u; G.sod_lost = 0u;
    sod_translate(b);
    IL_RX_PENDING_CH0 = 1u;
    stock_can_rx_ind(RH_3A6);
    stock_can_rx_ind(RH_3A7);
}

static void sod_watch(void)
{
    if ((G.sod_have != 0u) && (G.sod_lost == 0u) && (age_ms(G.t_3a2) > T_SOD_STALE)) {
        uint8_t inv[7] = {0, 0, 0, 0, 0, 0, 0};
        inv[1] = (uint8_t)(4u << 5);
        sod_put(inv, inv);
        G.sod_lost = 1u;
    }
}

/* Re-arm carrier handles whose stock MDT counter was left at 0xFF after a suppressed TX. */
static void rearm_carriers(void)
{
    static const uint8_t idx_tbl[9] = {
        H_3D4 - 2u, H_3D3 - 2u, H_3D0 - 2u, H_3C2 - 2u, H_3C1 - 2u, H_3CA - 2u,
        H_18A - 2u, H_187 - 2u, H_186 - 2u
    };
    uint32_t now = OS_UPTIME_MS;
    if (!gate_is_active() || ign_is_off()) {
        for (uint32_t k = 0; k < 9u; k++) G.t_ff[k] = 0u;
        G.lca.t_ff_dbg = 0u;
        G.t_ff_fdsm = 0u;
        return;
    }
    {   /* debug carrier (handle 4 = FF4 0x3D7) */
        volatile uint8_t *c = &SCHED_MDT_CNT[H_3D7 - 2u];
        if (*c != 0xFFu) G.lca.t_ff_dbg = 0u;
        else if (G.lca.t_ff_dbg == 0u) G.lca.t_ff_dbg = now;
        else if ((now - G.lca.t_ff_dbg) > 60u) {
            uint32_t psw = stock_get_psw();
            di();
            if (*c == 0xFFu) *c = 0u;
            ei_if(psw);
            G.lca.t_ff_dbg = 0u;
        }
    }
    {   /* passive FDSM 0x269 carrier (handle 2 = FF4 0x3F2, 30 ms) */
        volatile uint8_t *c = &SCHED_MDT_CNT[H_3F2 - 2u];
        if (*c != 0xFFu) G.t_ff_fdsm = 0u;
        else if (G.t_ff_fdsm == 0u) G.t_ff_fdsm = now;
        else if ((now - G.t_ff_fdsm) > 60u) {
            uint32_t psw = stock_get_psw();
            di();
            if (*c == 0xFFu) *c = 0u;
            ei_if(psw);
            G.t_ff_fdsm = 0u;
        }
    }
    uint32_t acc_ok = ccm_online() && ign_live();
    uint32_t lca_tx_ok = ign_live() && (G.t_160 != 0u) && (age_ms(G.t_160) <= (T_SPD_FRESH + 500u));
    for (uint32_t k = 0; k < 9u; k++) {
        if (k == 1u && !lca_tx_ok) { G.t_ff[k] = 0u; continue; }
        if (k >= 6u && !acc_ok) { G.t_ff[k] = 0u; continue; }
        volatile uint8_t *c = &SCHED_MDT_CNT[idx_tbl[k]];
        if (*c != 0xFFu) { G.t_ff[k] = 0u; continue; }
        if (G.t_ff[k] == 0u) { G.t_ff[k] = now; continue; }
        if ((now - G.t_ff[k]) > 60u) {
            uint32_t psw = stock_get_psw();
            di();
            if (*c == 0xFFu) *c = 0u;
            ei_if(psw);
            G.t_ff[k] = 0u;
        }
    }
}

static uint32_t min_dlc_for_id(uint32_t id)
{
    switch (id) {
    case 0x0C8u: case 0x140u: case 0x160u: case 0x2E0u: case 0x200u: case 0x3A2u:
    case 0x010u: case 0x190u: case 0x310u: case 0x030u: case 0x2D0u: case 0x150u: return 8u;
    case 0x180u: case 0x360u: case 0x3EAu: return 6u;
    case 0x138u: return 3u;
    case 0x208u: case 0x080u: case 0x1A0u: case 0x270u: return 2u;
    case 0x250u: case 0x1A8u: return 1u;
    default: return 9u;
    }
}

/* One switch (bit 1 = LKA, 2 = LCA). While the shim is its master the state stands until the IPC level has agreed with it
 * (T_SW_ECHO_MIN after an echo was sent) or the window is over, when the IPC level is taken; from then on a level is taken
 * when SW_DEBOUNCE frames in a row ask for it. */
static void sw_step(volatile uint8_t *state, volatile uint8_t *cnt, volatile uint32_t *t_chg, uint8_t bit, uint8_t req, uint32_t expired)
{
    if ((G.sw_master & bit) != 0u) {
        if (!expired) {
            if (G.echo_sent == 0u || age_ms(G.t_echo) < T_SW_ECHO_MIN || req != *state) { *cnt = 0u; return; }
            *cnt = (uint8_t)(*cnt + 1u);
            if (*cnt < SW_DEBOUNCE) return;
        } else if (req != *state) {
            *state = req;                                            /* the IPC kept its own level for the whole window: take it */
            *t_chg = OS_UPTIME_MS;
        }
        G.sw_master = (uint8_t)(G.sw_master & (uint8_t)~bit);        /* from here on levels are followed */
        *cnt = 0u;
        return;
    }
    /* follow mode. The IPC copies the echo 66..190 ms late, so right after a change of the state it may still show the old
     * level: following that would start a ring (state and IPC level chasing each other, D7 <-> D6). OFF is always taken at
     * once; ON only T_SW_ECHO_MIN after the last change, when the echo of that change has made its round. A level that
     * differs without a button hold therefore always settles on OFF. */
    if (req == *state || (req != 0u && fresh_ms(*t_chg, T_SW_ECHO_MIN))) { *cnt = 0u; return; }
    *cnt = (uint8_t)(*cnt + 1u);
    if (*cnt >= SW_DEBOUNCE) { *state = req; *t_chg = OS_UPTIME_MS; *cnt = 0u; }
}

/* ======================================================================= RX hook */
__attribute__((section(".text.rx_gate_c")))
uint32_t rx_gate_c(uint32_t ch)
{
    if (ch == 1u) {
        if (gate_is_active()) {
            uint32_t cid = RX_MBOX_ID(1u) & 0x7FFu;
            uint32_t dlc1 = RX_MBOX_PTR(1u) >> 28;
            if ((cid == 0x100u || cid == 0x101u || cid == 0x171u) && dlc1 >= 2u) {
                G.ccm_seen = 1u;
                G.t_ch1_ccm = OS_UPTIME_MS;
            }
        }
        return stock_can_rx_common(ch);
    }
    if (ch != 0u) return stock_can_rx_common(ch);

    uint32_t can_id = RX_MBOX_ID(0u) & 0x7FFu;
    uint32_t dlc    = RX_MBOX_PTR(0u) >> 28;
    if (can_id == 0x4BFu) return stock_can_rx_common(ch);  /* slot 0: boot loopback self-test */
    if (!gate_is_active()) return 0u;                      /* grace / safe mode: drop, no copy into FF4 buffers */
    if (dlc > 8u || dlc < min_dlc_for_id(can_id)) return 0u;           /* per-ID minimum DLC guard before touching stale mailbox bytes */

    uint8_t b[8];
    {
        const volatile uint8_t *s = RX_MBOX_DATA(0u);
        for (uint32_t i = 0; i < 8u; i++) b[i] = s[i];
    }
    uint32_t now = OS_UPTIME_MS;
    uint8_t bit = 0u;

    switch (can_id) {
    case 0x0C8u: {
        bit = 0x01u;
        uint8_t pm = (uint8_t)((b[5] >> 3) & 0x1Fu);
        uint8_t rq_lka = (uint8_t)((b[4] >> 1) & 1u), rq_lca = (uint8_t)((b[4] >> 3) & 1u);
        uint32_t live = ign_live();
        uint32_t run = (pm >= 6u);
        uint32_t new_cycle = run && (G.ign_seen == 0u || G.ign_run == 0u);
        uint32_t spd_known = (G.spd_invalid == 0u) && fresh_ms(G.t_160, T_SPD_FRESH);
        /* new ignition cycle (or 0x0C8 came back after a gap): restart the 0x430 AccEnbl window */
        if (!live || !run) { G.t_sel = now; G.sel_armed = 0u; }
        /* data first, the ignition state last: the TX hook sends as soon as G.ign_run and G.t_c8 say RUN */
        G.daylight = (uint8_t)((b[0] >> 4) & 1u);
        G.park_brake = (uint8_t)((b[3] >> 6) & 1u);
        G.knob = (uint8_t)(b[7] & 3u);                                  /* Mk3.5 BCM 0x0C8 b7[1:0] = HeadlampKnobPos */
        G.c8_b4 = b[4];
        G.set_drv_alert = (uint8_t)((b[3] >> 1) & 1u);
        G.set_lka_mode = (uint8_t)((b[4] >> 6) & 3u);
        G.set_lka_sens = (uint8_t)((b[4] >> 2) & 1u);
        G.set_ldw_intns = (uint8_t)((b[4] >> 4) & 3u);
        if (!run) {
            G.ign_run = 0u;                                             /* first: the TX hook goes silent */
            G.t_c8 = now;
            G.ign_seen = 1u;
            G.sw_wait = 0u;
            G.echo_init = 0u;
            G.foreign_acc = 0u;
            G.lka_user_on = 0u;
            G.lca_user_on = 0u;
            G.sw_master = 0u;
            G.acc_ff4_rq = 0u;
            G.ff4_cancel = 0u;
            G.pcm_acc_state = 0u;
            G.cc_normal = 0u;
            G.acc_brk_actv = 0u;
            G.t_2d0 = 0u;
            lca_v3b_reset(&G.lca);
        } else {
            /* IPC request levels: 0x0C8 b4.1 LKA (echo 0x1B5 b3.0), b4.3 LCA (echo 0x1B5 b4.4); 1 = ON.
             * The IPC copies the echo back except for 2 s after a button press, so a pure follower latches whatever the
             * bus showed at start (LKA: OFF). Like the stock camera the shim is the master at an ignition start: both ON,
             * until the IPC agrees. If the car is already moving the camera was restarted on the road: the IPC still holds
             * the driver's choice, so it is taken as it is (a switch that was OFF must not come back ON by itself).
             * Until the first speed frame tells which case it is (at most T_SW_SPD_WAIT) the IPC levels are passed through
             * and 0x1B5 (the echo) is held back. */
            if (new_cycle) G.sw_wait = 1u;
            /* 0x0C8 back after a gap: OFF wins. An OFF level of the IPC is taken with this first frame (the driver may have
             * pressed OFF meanwhile); a switch that is OFF stays OFF as master until the IPC agrees, so it cannot come back
             * ON from the IPC's cold levels. */
            else if (!live) {
                /* echo_sent: the TX hook leaves the start phase by itself (age of t_ign_on) and may have sent valid echoes
                 * during the gap - then the IPC has seen ON and an OFF level is a real request. */
                uint8_t in_init = (uint8_t)(G.echo_init != 0u && G.echo_sent == 0u);
                G.echo_init = 0u;                                       /* before t_ign_on moves: the start phase never comes back */
                if (in_init) {
                    /* the gap began inside the start phase and only start frames went out: the IPC's LKA 0 may be nothing
                     * but its copy of the start frame, so it is not an OFF request. Stay the master of both (never steering
                     * against an OFF level), and send the real echo from now on. */
                    G.sw_master = 3u; G.lka_user_on = 1u; G.lca_user_on = 1u;
                } else {
                    if (rq_lka == 0u && G.lka_user_on != 0u) { G.lka_user_on = 0u; G.t_sw_chg[0] = now; }
                    if (rq_lca == 0u && G.lca_user_on != 0u) { G.lca_user_on = 0u; G.t_sw_chg[1] = now; }
                    G.sw_master = (uint8_t)((G.lka_user_on ? 0u : 1u) | (G.lca_user_on ? 0u : 2u));
                }
            } else if (G.echo_init != 0u && age_ms(G.t_ign_on) >= T_ECHO_INIT) G.echo_init = 0u;
            if (!live) { G.t_ign_on = now; G.echo_sent = 0u; G.sw_cnt_lka = 0u; G.sw_cnt_lca = 0u; }
            if (G.sw_wait != 0u) {
                if (!spd_known && age_ms(G.t_ign_on) < T_SW_SPD_WAIT) {
                    G.lka_user_on = rq_lka; G.lca_user_on = rq_lca; G.sw_master = 0u;
                } else {
                    if (spd_known && G.spd_0p01 >= SW_MOVING) {         /* restart on the road */
                        G.lka_user_on = rq_lka; G.lca_user_on = rq_lca; G.sw_master = 0u;
                    } else {                                            /* standstill (or no speed frame at all): ignition start */
                        G.sw_master = 3u;                               /* before the states: steer_enabled() must never see ON without it */
                        G.lka_user_on = 1u; G.lca_user_on = 1u;
                        G.echo_sent = 0u;                               /* no echo was sent yet (0x1B5 is held back while sw_wait) */
                        G.echo_init = 1u;                               /* t_ign_on = the first RUN frame of this start */
                    }
                    G.sw_cnt_lka = 0u; G.sw_cnt_lca = 0u;
                    G.sw_wait = 0u;
                }
            } else if (live) {
                /* the IPC can only copy an echo that was really sent: the window runs from the first 0x1B5 of this start */
                uint32_t expired = (G.echo_sent != 0u) ? (age_ms(G.t_echo) >= T_SW_MASTER) : (age_ms(G.t_ign_on) >= T_SW_NOECHO);
                sw_step(&G.lka_user_on, &G.sw_cnt_lka, &G.t_sw_chg[0], 1u, rq_lka, expired);
                sw_step(&G.lca_user_on, &G.sw_cnt_lca, &G.t_sw_chg[1], 2u, rq_lca, expired);
            }
            G.t_c8 = now;
            G.ign_seen = 1u;
            G.ign_run = 1u;
        }
        push_3b3();
        push_3c3_334();
        push_083();
        if (G.ign_run) push_keepalives();
        push_417();                                                     /* also with ignition off, so no stale state stays */
        break;
    }
    case 0x160u: {
        bit = 0x02u;
        uint16_t spd = (uint16_t)((((uint16_t)(b[2] & 0x7Fu)) << 8) | b[3]);
        uint16_t la  = (uint16_t)((((uint16_t)(b[0] & 3u)) << 8) | b[1]);
        if (spd != 0x7FFFu) G.spd_0p01 = spd;                           /* value before its valid flag */
        G.spd_invalid = (spd == 0x7FFFu) ? 1u : 0u;
        G.la_invalid  = (la == 0x03FFu) ? 1u : 0u;
        if (!G.la_invalid) {
            G.last_la_raw = la;
            G.la_raw_ff4 = (uint16_t)(((uint32_t)la * 7u) / 2u + 2210u);
        }
        G.t_160 = now;                                                  /* after the data it dates */
        push_077_092();
        push_213();
        push_202();
        {
            uint8_t z[6] = {0, 0, 0, 0, 0, 0};
            rx_put(RB_416, z, 6u, RH_416);
        }
        break;
    }
    case 0x180u: {
        uint16_t lat = (uint16_t)((((uint16_t)(b[2] & 3u)) << 8) | b[3]);
        uint16_t yaw = (uint16_t)((((uint16_t)(b[4] & 0x0Fu)) << 8) | b[5]);
        if (lat == 0x03FFu) G.lat_invalid = 1u;
        else { G.lat_invalid = 0u; G.lat_raw_ff4 = (uint16_t)(((uint32_t)lat * 7u) / 2u + 2210u); }
        G.yaw_comp_raw = (yaw == 0x0FFFu) ? 0x0800u : yaw;
        push_077_092();
        break;
    }
    case 0x208u: {
        uint16_t y = (uint16_t)(((uint16_t)b[0] << 8) | b[1]);
        uint8_t qf = 0x30u;
        if (y == 0xFFFFu) { y = 0x7EF4u; qf = 0x00u; }
        uint8_t d[7] = {0, 0, 0, 0, 0, 0, 0};
        d[2] = (uint8_t)(y >> 8); d[3] = (uint8_t)y; d[6] = qf;
        rx_put(RB_091, d, 7u, RH_091);
        break;
    }
    case 0x190u: {
        rx_put(RB_217, b, 8u, RH_217);
        break;
    }
    case 0x2D0u: {
        /* V2X: real Mk3.5 ABS_AcsStatus AccBrkActv (b6.7) -> FF4 RB_213 b5.3 & b7.6 */
        G.t_2d0 = now;
        G.acc_brk_actv = (uint8_t)((b[6] >> 7) & 1u);
        push_213();
        break;
    }
    case 0x010u: {
        bit = 0x04u;
        uint8_t sign = (uint8_t)((b[4] >> 7) & 1u), valid = (uint8_t)((b[6] >> 7) & 1u);
        uint32_t raw15 = (((uint32_t)(b[6] & 0x7Fu)) << 8) | b[7];
        int32_t deg = (int32_t)((raw15 * 450u) >> 10);
        if (sign) deg = -deg;
        G.steer_0p1 = (int16_t)deg;
        int32_t r7e = clampi(32000 + deg, 0, 65535);
        int32_t r76 = clampi(16000 + deg, 0, 32767);
        uint8_t qf = valid ? 3u : 0u;
        uint8_t a[6] = {0, 0, 0, 0, 0, 0}, c[3], e[2];
        a[0] = (uint8_t)((uint32_t)r7e >> 8); a[1] = (uint8_t)r7e;
        a[2] = (uint8_t)(((uint32_t)r76 >> 8) & 0x7Fu); a[3] = (uint8_t)r76;
        a[5] = (uint8_t)(qf << 2);
        c[0] = (uint8_t)(((uint32_t)r76 >> 8) & 0x7Fu); c[1] = (uint8_t)r76; c[2] = (uint8_t)(qf << 6);
        e[0] = (uint8_t)((uint32_t)r7e >> 8); e[1] = (uint8_t)r7e;
        rx_put(RB_07E, a, 6u, RH_07E);
        rx_put(RB_076, c, 3u, RH_076);
        rx_put(RB_085, e, 2u, RH_085);
        break;
    }
    case 0x140u: {
        uint8_t h_off = (uint8_t)((b[7] >> 5) & 1u), deny = (uint8_t)((b[7] >> 4) & 1u), avail = (uint8_t)((b[7] >> 2) & 3u);
        uint8_t rc = (uint8_t)(b[5] & 0x0Fu);
        uint8_t cs_exp = (uint8_t)~(((uint32_t)rc << 4) + ((uint32_t)avail << 2) + ((uint32_t)deny << 1) + (uint32_t)h_off);
        if (b[6] != cs_exp) return 0u;                                /* Mk3.5 PSCM 0x140 checksum */
        bit = 0x08u;
        /* rolling-counter replay/freeze guard: identical RC does not refresh t_140 or stock 0x3CC/0x082 */
        if (G.pscm_rc_seen == 0u || rc != G.pscm_rc_prev) {
            G.pscm_rc_seen = 1u;
            G.pscm_rc_prev = rc;
            G.pscm_rc_same = 0u;
            G.pscm_avail = avail;
            G.pscm_deny  = deny;
            G.t_140 = now;                                            /* after the data it dates */
            uint8_t conf = h_off ? 0u : 1u;
            uint8_t c3 = (uint8_t)((h_off << 7) | (deny << 6) | (avail << 4) | (conf << 3));
            uint8_t z = 0u;
            rx_put(RB_3CC, &c3, 1u, RH_3CC);
            rx_put(RB_082, &z, 1u, 0x31u);
            push_417();                                               /* avail/deny change reaches the camera at once */
        } else if (G.pscm_rc_same < 255u) {
            G.pscm_rc_same++;
        }
        break;
    }
    case 0x080u: {
        bit = 0x80u;
        G.t_080 = now;
        G.reverse_gear = (uint8_t)((b[0] >> 5) & 1u);
        G.brake_pressed = (uint8_t)((b[0] >> 2) & 1u);
        uint8_t d[3];
        d[0] = (uint8_t)((b[0] & 3u) | 0xC0u); d[1] = b[1]; d[2] = 0u;
        rx_put(RB_204, d, 3u, RH_204);
        push_gear_brake();
        break;
    }
    case 0x138u:
        G.gear_cur = (uint8_t)((b[2] >> 4) & 7u);
        push_gear_brake();
        break;
    case 0x360u: {
        G.high_beam_active = (uint8_t)((b[0] >> 5) & 1u);
        G.odo[0] = b[3]; G.odo[1] = b[4]; G.odo[2] = b[5];
        uint8_t o[6];
        /* Keep b0.2=1 (0x07) consistent with push_keepalives() so DAT_febd09da never toggles */
        o[0] = 0x07u; o[1] = b[3]; o[2] = b[4]; o[3] = b[5]; o[4] = acc_sel_b4(); o[5] = 0u;
        rx_put(RB_430, o, 6u, RH_430);
        push_3c3_334();
        break;
    }
    case 0x2E0u:
        G.hb_drum_2e0 = (uint8_t)((b[7] >> 5) & 1u);
        push_3c3_334();
        break;
    case 0x310u: {
        G.turn_signal = (uint8_t)((b[4] >> 6) & 3u);
        uint8_t rain = (uint8_t)(((b[3] & 0x1Fu) != 0u) ? 1u : 0u);
        G.wiper_on = rain;
        push_083();
        push_438(rain);
        break;
    }
    case 0x030u: {
        G.t_030 = now;
        G.set30_b2 = b[2]; G.set30_b4 = b[4]; G.set30_b6 = b[6];
        G.cc_btn_raw = (uint16_t)((((uint16_t)(b[4] & 7u)) << 8) | b[5]);
        G.btn_onoff = (uint8_t)((b[5] >> 3) & 1u);
        G.btn_resume = (uint8_t)(b[4] & 1u);
        G.btn_set_inc = (uint8_t)((b[1] >> 6) & 1u);
        push_083();
        break;
    }
    case 0x1A0u: {
        bit = 0x40u;
        G.t_1a0 = now;
        G.pcm_acc_state = (uint8_t)(b[1] & 7u);
        push_gear_brake();
        break;
    }
    case 0x200u:
        G.setspd_raw = (uint16_t)((((uint16_t)(b[6] & 1u)) << 8) | b[7]);
        push_202();
        break;
    case 0x270u:
        G.t_270 = now;
        G.amb_raw = (uint16_t)((((uint16_t)(b[0] & 3u)) << 8) | b[1]);
        break;
    case 0x3EAu:
        if (G.h_have == 0u || ((b[0] >> 4) != G.h_alive)) {
            G.h_have = 1u;
            G.h_alive = (uint8_t)(b[0] >> 4);
            G.h_flags = (uint8_t)(b[0] & 0x0Fu);
            G.h_cur_lim = b[1]; G.h_next_lim = b[2]; G.h_kappa = b[3]; G.h_curve_d2 = b[4]; G.h_next_d2 = b[5];
            G.t_3ea = now;
            bit = 0x20u;
        }
        break;
    case 0x3A2u:
        bit = 0x10u;
        sod_rx(b);
        break;
    case 0x150u:
        G.cc_normal = (uint8_t)(((b[2] >> 6) & 1u) == 0u);  /* b2.6 1=Adaptive, 0=Normal */
        break;
    case 0x250u: case 0x1A8u:
        G.foreign_acc = 1u;
        G.t_foreign = now;
        G.acc_ff4_rq = 0u;
        G.ff4_cancel = 0u;
        G.acc_brk_actv = 0u;
        G.t_2d0 = 0u;
        push_213();
        push_gear_brake();
        break;
    default:
        return 0u;
    }
    if (dlc >= 1u) {
        G.rx_mk35_total++;
        G.seen_mask |= bit;
        G.last_rx_ms = now;
    }
    sod_watch();
    rearm_carriers();
    return 0u;
}

/* ======================================================================= TX side: sources from the FF4 TX buffers (read only) */
typedef struct {
    uint8_t valid;
    uint8_t cam_ok;
    uint8_t gf_mask;
    uint8_t dist_code;
    uint8_t dm_min, dm_max;      /* nearest / farthest AdbBrdrDist enum of the active zones */
    uint8_t n;                   /* number of active zones */
    int32_t A, C, B;
} zone_t;

static const uint8_t k_dist_code[16] = {3, 8, 15, 25, 35, 45, 55, 65, 75, 100, 140, 180, 220, 239, 239, 239};

static void fuse_zones(zone_t *z)
{
    static const uint8_t hs[3] = {H_3D4, H_3C1, H_3C2};
    uint8_t d8[8], d9[8], s[8];
    uint32_t have = 0u, ok;
    z->valid = 0u; z->dist_code = 0xF0u; z->A = -1; z->C = 0x7FFF; z->B = -1; z->cam_ok = 0u; z->gf_mask = 0u;
    z->dm_min = 15u; z->dm_max = 0u;
    ok = rd_tx(H_3D8, d8);
    z->cam_ok = (uint8_t)(ok && (((d8[4] >> 2) & 3u) == 0u));
    if (rd_tx(H_3D9, d9)) z->gf_mask = (uint8_t)((d9[3] >> 2) & 3u);
    uint8_t cur[24];
    for (uint32_t i = 0; i < 3u; i++) {
        if (!rd_tx(hs[i], s)) { for (uint32_t k = 0; k < 8u; k++) cur[i * 8u + k] = 0u; continue; }
        for (uint32_t k = 0; k < 8u; k++) cur[i * 8u + k] = s[k];
        int32_t A = ((int32_t)s[0] << 3) | (s[1] >> 5);
        int32_t B = (((int32_t)s[1] & 1) << 8) | s[2];
        int32_t C = ((int32_t)s[3] << 3) | (s[4] >> 5);
        uint32_t intns = (s[1] >> 3) & 3u, mode = (s[1] >> 1) & 3u;
        if (A >= 2045 || C >= 2045 || B >= 509 || intns != 0u || mode == 0u) continue;
        have++;
        if (A > z->A) z->A = A;
        if (C < z->C) z->C = C;
        if (B > z->B) z->B = B;
        uint32_t dl = s[7] >> 4, dr = s[7] & 0x0Fu;
        uint32_t dm = (dl < dr) ? dl : dr;
        uint32_t dx = (dl < dr) ? dr : dl;
        if (dm < z->dm_min) z->dm_min = (uint8_t)dm;
        if (dx > z->dm_max) z->dm_max = (uint8_t)dx;
        uint8_t dc = k_dist_code[dm];
        if (z->dist_code == 0xF0u || dc < z->dist_code) z->dist_code = dc;
    }
    z->valid = (uint8_t)(have != 0u);
    z->n = (uint8_t)have;
    uint32_t chg = 0u;
    for (uint32_t i = 0; i < 24u; i++) { if (G.zone_prev[i] != cur[i]) { chg = 1u; G.zone_prev[i] = cur[i]; } }
    if (chg || G.t_zone_change == 0u) G.t_zone_change = OS_UPTIME_MS;
    if (z->valid && (age_ms(G.t_zone_change) > T_ZONE_FROZEN) && (G.spd_0p01 > 2000u)) z->valid = 0u;
}

typedef struct {
    uint8_t  have, conf, cls, ttc_raw;
    uint16_t dist_dm;
    int16_t  lat_dm;
    int32_t  vrel_dms;
} tgt_t;
#define TTC_NONE_RAW 126u    /* 6.30 s: what the stock packer sends without a target (127 = saturated) */

static void get_3d7(tgt_t *t)
{
    uint8_t s[8];
    t->have = 0u;
    if (!rd_tx(H_3D7, s)) return;
    t->dist_dm = (uint16_t)(((uint16_t)s[0] << 2) | (s[1] >> 6));
    t->conf = (uint8_t)(s[1] & 3u);
    t->cls = (uint8_t)((s[1] >> 2) & 0x0Fu);
    /* CmbbObjDistLat_L_Actl (0.1 m, -25.5 offset) is s[5][5:0]:s[6][7:5] */
    t->lat_dm = (int16_t)(((((int16_t)(s[5] & 0x3Fu)) << 3) | (s[6] >> 5)) - 255);
    t->ttc_raw = (uint8_t)(s[3] & 0x7Fu);
    t->vrel_dms = (int32_t)((((int32_t)s[4] << 2) | (s[5] >> 6)) - 1021);
    t->have = 1u;
}

static uint32_t tgt_is_ped(const tgt_t *t)   { return t->have && t->conf == 3u && (t->cls == 4u || t->cls == 5u) && t->dist_dm != 0u; }

/* The light zone belongs to the 0x3D7 target: it is the ONLY active zone, its borders lie inside the target's silhouette
 * (2 m wide) + 1.0 deg, and no border is in a farther distance bucket than the target (one bucket nearer is tolerated).
 * A second light source (oncoming car) breaks at least one of these; in doubt the class stays "oncoming" (beam dips).
 * Angles 0.01 deg, + = left. The sign of the 0x3D7 lateral offset is not proven, so both signs are tried. */
static uint32_t zone_is_target(const zone_t *z, const tgt_t *t)
{
    static const uint8_t lim_m[4] = {15, 25, 50, 75};
    int32_t d = (int32_t)t->dist_dm;
    int32_t left = 2 * z->A - 2000, right = 2 * z->C - 2000;
    int32_t c = (5730 * (int32_t)t->lat_dm) / d;
    int32_t env = 57300 / d + 100;
    if (!z->valid || z->n != 1u || left < right) return 0u;
    if (!((left <= c + env && right >= c - env) || (left <= env - c && right >= -c - env))) return 0u;
    uint32_t b = 0u;
    while (b < 4u && d >= 10 * (int32_t)lim_m[b]) b++;
    return ((uint32_t)z->dm_min + 1u >= b) && ((uint32_t)z->dm_max <= b);
}

static uint32_t tgt_is_preceding(const tgt_t *t, const zone_t *z)
{
    if (!t->have || t->conf < 2u || t->cls != 1u || t->dist_dm == 0u || t->dist_dm > 800u) return 0u;
    int32_t v_ego_dms = (int32_t)(((uint32_t)G.spd_0p01 * 5u) / 18u) / 10;
    if (t->lat_dm > 40 || t->lat_dm < -40) return 0u;
    if ((v_ego_dms + t->vrel_dms) <= 20) return 0u;
    return zone_is_target(z, t);
}

static uint32_t tsr_s1(const uint8_t *s)
{
    return (s[3] >= 1u && s[3] <= 250u) ? s[3] : 0u;
}

static uint32_t urban_now(void)
{
    uint8_t s[8];
    if (rd_tx(H_3CD, s) && tsr_s1(s) != 0u && tsr_s1(s) <= 50u) { G.t_tsr = OS_UPTIME_MS; }
    if (fresh_ms(G.t_tsr, T_TSR_URBAN)) return 1u;
    return horizon_fresh() && ((G.h_flags & 8u) == 0u) && G.h_cur_lim != 0u && G.h_cur_lim <= 50u;
}

static uint32_t weather_active(const uint8_t *s3cd)
{
    uint8_t r = (uint8_t)((s3cd[6] >> 1) & 7u);
    return ((r == 3u) && G.wiper_on) || ((r == 4u) && snow_temp_ok());
}

/* ----------------------------------------------------------------------- 0x0A5  <-  FF4 0x3D3 (handle 6), 20 ms */
#define V2C_MIN_SPD_0P01      0
#define V2C_FRZ_MAX          30
#define V2C_DELTA_MAX       120
#define V2C_REF_LIM        1950
#define LS (G.lca)

static void lca_pack(uint8_t *out, int32_t kappa, int32_t ref, uint32_t cnt, uint32_t mode, uint32_t ramp, uint32_t intns)
{
    uint32_t u_curv = (uint32_t)(kappa + 2048) & 0xFFFu, u_ref = (uint32_t)(ref + 2048) & 0xFFFu;
    cnt &= 0x0Fu; intns &= 3u;
    out[0] = 0x00u;
    out[1] = (uint8_t)(0x0Cu | intns);
    out[3] = (uint8_t)(((ramp & 1u) << 7) | ((mode & 7u) << 4) | ((u_ref >> 8) & 0x0Fu));
    out[4] = (uint8_t)u_ref;
    out[6] = (uint8_t)((cnt << 4) | ((u_curv >> 8) & 0x0Fu));
    out[7] = (uint8_t)u_curv;
    uint32_t sum_ste = (ramp & 1u) + ((u_ref >> 8) & 0x0Fu) + (u_ref & 0xFFu) + ((u_curv >> 8) & 0x0Fu) + (u_curv & 0xFFu) + cnt;
    uint32_t sum_act = intns + ((mode & 7u) << 5) + (cnt << 4) + 12u;
    out[2] = (uint8_t)~sum_ste;
    out[5] = (uint8_t)~sum_act;
}

static int32_t lca_decay_val(volatile lca_v2c_state_t *st)
{
    int32_t prev = st->ref_filt - ((st->ref_filt * 12) >> 6);
    if (prev > -10 && prev < 10) prev = 0;
    st->ref_filt = prev;
    return prev;
}

void lca_v3b_reset(volatile lca_v2c_state_t *st)
{
    st->ref_filt = 0;
    st->active   = 0u;
}

/* no 0x0A5 is being sent: forget the lane display state, so nothing stale is shown when sending resumes */
static void lane_reset(void)
{
    G.vis = 0u; G.vis_raw = 0u; G.vis_cnt[0] = 0u; G.vis_cnt[1] = 0u; G.spd_gate = 0u;
    G.ldw_out = 7u; G.lka_out = 7u; G.t_lca_exit = 0u;
}

__attribute__((noinline, used, section(".text.lca_v3b_step")))
uint32_t lca_v3b_step(volatile lca_v2c_state_t *st, const lca_v2c_in_t *in, uint8_t *out)
{
    const uint8_t *src = in->src;
    if (!in->src_present || !in->spd_valid) {
        int32_t prev = lca_decay_val(st);
        st->active = 0u;
        lca_pack(out, 0, prev, st->cnt, 7u, 0u, in->ldw_intns);
        st->cnt = (uint8_t)((st->cnt + 1u) & 0x0Fu);
        return 7u;
    }
    uint32_t lat_rq  = (src[4] >> 2) & 7u;
    uint32_t same = st->prev_valid;
    for (uint32_t i = 0; i < 8u; i++) if (st->prev3d3[i] != src[i]) same = 0u;
    if (same && lat_rq == 1u && in->spd_0p01 > 500u) {
        if (st->frozen_ticks < 0xFFFFu) st->frozen_ticks++;
    } else {
        st->frozen_ticks = 0u;
        for (uint32_t i = 0; i < 8u; i++) st->prev3d3[i] = src[i];
        st->prev_valid = 1u;
    }
    uint32_t frozen_trip = (st->frozen_ticks > V2C_FRZ_MAX);
    uint32_t inhibit = (in->pscm_fresh == 0u) || (in->pscm_deny != 0u) || (in->pscm_avail != 3u);
    uint32_t mode = (lat_rq == 1u && !frozen_trip && !inhibit) ? 6u : 7u;
    st->active = (mode == 6u) ? 1u : 0u;
    int32_t kappa = 0, out_ref;

    if (mode == 6u) {
        int32_t s_curv = (((int32_t)src[0] << 3) | (src[1] >> 5)) - 1000;
        int32_t s_rate = ((((int32_t)(src[1] & 0x1F)) << 8) | src[2]) - 4096;
        int32_t s_an   = (((int32_t)src[3] << 3) | (src[4] >> 5)) - 1000;
        int32_t s_off  = (((int32_t)src[5] << 2) | (src[6] >> 6)) - 512;
        int32_t v_cms  = ((int32_t)in->spd_0p01 * 5) / 18;
        int32_t L_prev_m = clampi((v_cms * 18) / 10000, 3, 15);
        int32_t k_true   = s_curv * 4 + (s_rate * L_prev_m) / 20;
        int32_t ak       = (k_true < 0) ? -k_true : k_true;
        int32_t k_exc    = clampi(ak - 200, 0, 1800);
        kappa            = clampi(k_true, -2048, 2047);
        int32_t ref_ff   = (k_true * 54) >> 8;
        int32_t L_base   = clampi(4800 + (v_cms * 500) / 1000, 4800, 6000);
        int32_t stiff    = 1024 + (k_exc * 40) / 1000;
        int32_t L_eff    = clampi((L_base * 1024) / stiff, 4700, 6000);
        int32_t ref_lat  = (s_off * 20000) / L_eff;
        int32_t ref_head = (s_an * 40) / 10;
        int32_t ref_tgt  = clampi(ref_ff + ref_lat + ref_head, -V2C_REF_LIM, V2C_REF_LIM);
        int32_t prev  = st->ref_filt;
        int32_t filt  = prev + ((((ref_tgt - prev) * 120) + 64) >> 7);
        int32_t delta = clampi(filt - prev, -V2C_DELTA_MAX, V2C_DELTA_MAX);
        out_ref = clampi(prev + delta, -V2C_REF_LIM, V2C_REF_LIM);
        st->ref_filt = out_ref;
    } else {
        out_ref = lca_decay_val(st);
    }
    lca_pack(out, kappa, out_ref, st->cnt, mode, 0u, in->ldw_intns);
    st->cnt = (uint8_t)((st->cnt + 1u) & 0x0Fu);
    return mode;
}

/* ---- V3B lane display state. Called once per 0x0A5 tick (20 ms).
 * A line counts as seen when the EyeQ rates it good (0x96, the grade its own lane path needs) in the stock snapshot of the
 * road message, the message counter moves, the EyeQ is in normal operation and the host has not blanked the LKA lines. */
static void lane_update(void)
{
    uint32_t now = OS_UPTIME_MS;
    uint8_t seq = EYEQ_RX_SEQ(0x1Bu), raw = 0u;
    if (seq != G.line_seq) { G.line_seq = seq; G.t_line_seq = now ? now : 1u; }
    if (fresh_ms(G.t_line_seq, T_LINE_STALE) && EYEQ_VISION_STATE == 2u && (HOST_VISION_FLAGS & 0xC0u) == 0x80u) {
        if (*(volatile uint8_t *)(EYEQ_LINE_L + 0x19u) == 0x96u) raw |= 1u;
        if (*(volatile uint8_t *)(EYEQ_LINE_R + 0x19u) == 0x96u) raw |= 2u;
    }
    G.vis_raw = raw;
    for (uint32_t i = 0; i < 2u; i++) {
        uint8_t want = (uint8_t)((raw >> i) & 1u), have = (uint8_t)((G.vis >> i) & 1u);
        if (want == have) { G.vis_cnt[i] = 0u; continue; }
        G.vis_cnt[i] = (uint8_t)(G.vis_cnt[i] + 1u);
        if (G.vis_cnt[i] >= (want ? VIS_ON_TICKS : VIS_OFF_TICKS)) { G.vis = (uint8_t)(G.vis ^ (1u << i)); G.vis_cnt[i] = 0u; }
    }
    if (G.spd_invalid != 0u || !fresh_ms(G.t_160, T_SPD_FRESH)) G.spd_gate = 0u;
    else if (G.spd_0p01 >= SPD_GATE_ON) G.spd_gate = 1u;
    else if (G.spd_0p01 < SPD_GATE_OFF) G.spd_gate = 0u;
}

static uint8_t lane_seen(void) { return G.spd_gate ? G.vis : 0u; }

/* stock Mk3.5 codes: 0 both sides, 5 right suppressed (left only), 3 left suppressed (right only), 7 both suppressed.
 * LKA off = (7,7). Stock leaves (0,6) through (x,7), never straight to (7,7): (0,7) for T_LCA_EXIT_LDW when no line code follows. */
static void lane_codes(uint32_t mode, uint32_t lka_on, uint8_t *ldw, uint8_t *lka)
{
    uint32_t tail = fresh_ms(G.t_lca_exit, T_LCA_EXIT_LDW);
    *lka = 7u;
    if (lka_on == 0u) { *ldw = tail ? 0u : 7u; return; }
    if (mode == 6u) { *ldw = 0u; *lka = 6u; return; }
    uint8_t v = lane_seen();
    uint8_t c = (v == 3u) ? 0u : (v == 1u) ? 5u : (v == 2u) ? 3u : 7u;
    uint32_t pscm_ok = fresh_ms(G.t_140, T_140_FRESH) && G.pscm_avail == 3u && G.pscm_deny == 0u;
    *ldw = (c == 7u && tail) ? 0u : c;
    if (pscm_ok && !fresh_ms(G.t_lca_exit, T_LCA_EXIT_HOLD)) *lka = c;
}

/* writes the two state fields into a packed 0x0A5 and redoes LaChecksum2 = ~(intns + 4*ldw + 32*lka + 16*cnt + 12) */
static void lane_pack(uint8_t *out, uint32_t ldw, uint32_t lka)
{
    uint32_t intns = out[1] & 3u, cnt = (uint32_t)out[6] >> 4;
    out[1] = (uint8_t)((ldw << 4) | 0x0Cu | intns);
    out[3] = (uint8_t)((out[3] & 0x8Fu) | (lka << 4));
    out[5] = (uint8_t)~(intns + (ldw << 2) + (lka << 5) + (cnt << 4) + 12u);
}

static uint32_t emit_0a5(uint32_t hwbuf, uint32_t h)
{
    lca_v2c_in_t in;
    uint8_t out[8];
    uint8_t lka_on = G.lka_user_on;                                    /* one reading for the whole frame */
    in.src_present = (uint8_t)rd_tx(H_3D3, in.src);
    if (!in.src_present) { for (uint32_t i = 0; i < 8u; i++) in.src[i] = 0u; }
    in.spd_0p01   = G.spd_0p01;
    in.spd_valid  = (uint8_t)((G.spd_invalid == 0u) && fresh_ms(G.t_160, T_SPD_FRESH));
    in.pscm_avail = G.pscm_avail;
    /* Force smooth Mode 7 decay when 0x0C8 has been missing > 500 ms (before KL30 silence at 1000 ms) */
    in.pscm_deny  = (uint8_t)((G.pscm_deny != 0u || lka_on == 0u || !steer_enabled() || age_ms(G.t_c8) > T_IGN_LCA_DECAY) ? 1u : 0u);
    in.pscm_fresh = (uint8_t)fresh_ms(G.t_140, T_140_FRESH);
    in.ldw_intns  = eff_ldw_intns();
    lca_v2c_state_t prev_ls;
    memcpy(&prev_ls, (const void *)&LS, sizeof(prev_ls));
    uint32_t mode = lca_v3b_step(&LS, &in, out);
    LS.dbg_mode  = (uint8_t)mode;
    LS.dbg_ref   = (int16_t)((int32_t)((((uint32_t)out[3] & 0x0Fu) << 8) | out[4]) - 2048);
    LS.dbg_kappa = (int16_t)((int32_t)((((uint32_t)out[6] & 0x0Fu) << 8) | out[7]) - 2048);
    LS.dbg_flags = (uint8_t)(((out[3] >> 7) << 7) | (in.spd_valid << 6) | (in.pscm_fresh << 5) | ((in.pscm_deny & 1u) << 4)
                             | ((LS.frozen_ticks > V2C_FRZ_MAX) ? 8u : 0u) | (in.src_present << 2) | (in.pscm_avail & 3u));
    uint8_t ldw, lka;
    lane_update();
    if (G.lka_out == 6u && mode != 6u) G.t_lca_exit = OS_UPTIME_MS ? OS_UPTIME_MS : 1u;
    lane_codes(mode, lka_on, &ldw, &lka);
    lane_pack(out, ldw, lka);
    if (send_raw_ch0_frame(hwbuf, h, 0x0A5u, out)) { G.ldw_out = ldw; G.lka_out = lka; return 1u; }
    memcpy((void *)&LS, &prev_ls, sizeof(prev_ls));
    return 0u;
}

/* ----------------------------------------------------------------------- debug mirror  <-  carrier FF4 0x3D7 (handle 4, 50 ms) */
#ifndef V2C_DBG_ID
#error "V2C_DBG_ID (proven-free HS-CAN ID) must be given by the build"
#endif
/* round(x * num) of an IEEE single given as its bits; num <= 500; NaN/Inf -> FX_BAD, large values saturate */
#define FX_BAD ((int32_t)0x80000000)
static int32_t fx(uint32_t u, uint32_t num)
{
    uint32_t e = (u >> 23) & 0xFFu;
    if (e == 0xFFu) return FX_BAD;
    if (e < 110u) return 0;                                 /* |x| < 2^-17: rounds to 0 for every num used */
    uint32_t p = (((u & 0x7FFFFFu) | 0x800000u) >> 9) * num;   /* < 2^24 */
    uint32_t r;
    if (e >= 141u) r = (e > 147u) ? 0x7FFFFFFFu : (p << (e - 141u));
    else { uint32_t sh = 141u - e; r = (sh > 25u) ? 0u : ((p + (1u << (sh - 1u))) >> sh); }
    return (u >> 31) ? -(int32_t)r : (int32_t)r;
}
static uint8_t fx_s8(uint32_t a, uint32_t num)              /* 0x80 = not a number, else saturated -127..127 */
{
    int32_t v = fx(*(volatile uint32_t *)a, num);
    return (v == FX_BAD) ? 0x80u : (uint8_t)clampi(v, -127, 127);
}
static uint8_t fx_u8(uint32_t a, uint32_t num)              /* 0xFF = not a number, else saturated 0..254 */
{
    int32_t v = fx(*(volatile uint32_t *)a, num);
    return (v == FX_BAD) ? 0xFFu : (uint8_t)clampi(v, 0, 254);
}
static uint8_t sat(uint32_t v, uint32_t max) { return (uint8_t)((v > max) ? max : v); }

/* page 2: what the EyeQ lane planner delivered (stock snapshot of DASP 0xA5) */
static void dbg_spp(uint8_t *out)
{
    volatile uint8_t *m = (volatile uint8_t *)EYEQ_SPP;
    uint32_t vm = EYEQ_VISION_STATE;
    uint8_t vc = (vm < 10u) ? (uint8_t)vm : (vm == 0x20u) ? 10u : (vm == 0x22u) ? 11u : 15u;
    out[1] = (uint8_t)((sat(m[0x15], 7u) << 5) | (sat(m[0x16], 7u) << 2) | sat(m[0x14], 3u));
    out[2] = (uint8_t)((m[0x17] ? 0x80u : 0u) | (m[0x18] ? 0x40u : 0u) | (sat(m[0x19], 7u) << 3) | sat(m[0x1A], 7u));
    out[3] = fx_u8(EYEQ_SPP + 0x10u, 20u);                  /* width, 0.05 m */
    out[4] = fx_s8(EYEQ_SPP + 0x00u, 20u);                  /* C0, 0.05 m, EyeQ sign */
    out[5] = fx_u8(EYEQ_SPP + 0x1Cu, 1u);                   /* range, 1 m */
    out[6] = (uint8_t)(((EYEQ_RX_SEQ(0x23u) & 0x0Fu) << 4) | vc);
    out[7] = fx_s8(EYEQ_SPP + 0x04u, 500u);                 /* C1, 0.002 rad */
}

static uint8_t dbg_q(uint32_t a)                            /* 0 rejected, 1 medium, 2 good, 3 no data yet */
{
    uint8_t q = *(volatile uint8_t *)(a + 0x19u);
    return (q == 0xF0u) ? 0u : (q == 0x69u) ? 1u : (q == 0x96u) ? 2u : 3u;
}

/* page 4 / 6: one recognised line before the planner (stock snapshot of DASP 0xE0) */
static void dbg_line(uint8_t *out, uint32_t a)
{
    volatile uint8_t *m = (volatile uint8_t *)a;
    out[1] = (uint8_t)((sat(*(volatile uint32_t *)(a + 0x20u), 15u) << 4) | sat(m[0x14], 15u));
    out[2] = (uint8_t)((dbg_q(a) << 6) | (sat(m[0x18], 3u) << 4) | (*(volatile uint8_t *)(EYEQ_ROAD + 0x14u) & 0x0Fu));
    out[3] = fx_u8(a + 0x1Cu, 200u);                        /* line probability, 0.5 % */
    out[4] = fx_s8(a + 0x00u, 20u);
    out[5] = fx_u8(a + 0x10u, 1u);
    out[6] = fx_s8(a + 0x04u, 500u);
    out[7] = EYEQ_RX_SEQ(0x1Bu);
}

/* page 8: why the EyeQ may distrust its lines (same snapshot); quality and state of both lines repeated for correlation */
static void dbg_why(uint8_t *out)
{
    volatile uint8_t *f = (volatile uint8_t *)EYEQ_ROAD_FLAGS;
    out[1] = (uint8_t)((f[1] ? 0x80u : 0u) | (f[2] ? 0x40u : 0u) | (f[3] ? 0x20u : 0u) | (dbg_q(EYEQ_LINE_L) << 2) | dbg_q(EYEQ_LINE_R));
    out[2] = f[4] & 0x7Fu;                                  /* bit 7 is not written by the EyeQ: never forwarded */
    out[3] = f[6] & 0x7Fu;
    out[4] = f[0];
    out[5] = (uint8_t)((sat(*(volatile uint8_t *)(EYEQ_LINE_L + 0x14u), 15u) << 4) | sat(*(volatile uint8_t *)(EYEQ_LINE_R + 0x14u), 15u));
    out[6] = *(volatile uint8_t *)(EYEQ_ROAD + 0x14u);
    out[7] = EYEQ_RX_SEQ(0x1Bu);
}

static uint8_t px_s8(uint32_t a) { return (uint8_t)clampi(*(volatile int16_t *)a, -127, 127); }

/* page 10: state of the EyeQ itself (stock snapshots of DASP 0xA1 and 0xE3): is the image obstructed, is the camera aligned */
static void dbg_state(uint8_t *out, uint8_t *seq)         /* seq: the counters this page was built from */
{
    volatile uint8_t *a = (volatile uint8_t *)EYEQ_APPDIAG;
    uint32_t w = *(volatile uint32_t *)(EYEQ_VISFN + 0x30u), h = HOST_VISION_FLAGS, b = 0u;
    seq[0] = EYEQ_RX_SEQ(0x17u);
    seq[1] = EYEQ_RX_SEQ(0x1Eu);
    for (uint32_t i = 0; i < 8u; i++) if (a[0x20u + i]) b |= 1u << i;
    out[1] = (uint8_t)b;                                    /* bits 3 and 7 are 1 at rest */
    out[2] = (uint8_t)w;
    out[3] = (uint8_t)(w >> 8);
    out[4] = (uint8_t)(((w >> 16) & 3u) | (*(volatile uint8_t *)(EYEQ_VISFN + 0x34u) ? 4u : 0u) | ((a[0x12] == 1u) ? 8u : 0u)
                       | ((seq[0] != LS.dbg_seq[0]) ? 0x10u : 0u) | ((seq[1] != LS.dbg_seq[1]) ? 0x20u : 0u)
                       | (h & 0xC0u));
    out[5] = px_s8(EYEQ_APPDIAG + 0x18u);
    out[6] = px_s8(EYEQ_APPDIAG + 0x1Au);
    out[7] = (uint8_t)((sat(a[0x3E], 3u) << 6) | (sat(a[0x2F], 3u) << 4) | (sat(a[0x2E], 3u) << 2) | sat(a[0x3F], 3u));
}

/* page 12: the camera's own lane-assist outputs (never forwarded) next to what the shim sends.
 *   b1 = FF4 0x3CA b0: [7:5] LkaActvStats_D2, [4:2] LdwActvStats, [1:0] intensity      b2 = FF4 0x3D8 b6: [7:3] LaActvStats_D_Dsply,
 *   [2:1] LaHandsOff_D_Dsply      b3, b4[7:4] = 0x3CA LaRefAng (12 bit)      b4[3] 0x3CA b4.7, b4[2:1] 0x3CA b4[6:5], b4[0] 0x3CA present
 *   b5 = 0x3CA LaCurvature upper 8 bits      b6 = [7:6] lines good this tick (R,L), [5:4] debounced (R,L), [3] speed gate,
 *   [2] 0x3D8 present, [1] LKA switch, [0] LCA switch      b7 = [7:5] LdwActvStats sent, [4:2] LkaActvStats sent, [1:0] hands-on sent */
static uint8_t hands_level(void);
static void dbg_lane(uint8_t *out)
{
    uint8_t a[8], d[8];
    uint32_t ha = rd_tx(H_3CA, a), hd = rd_tx(H_3D8, d);
    if (!ha) for (uint32_t i = 0; i < 8u; i++) a[i] = 0u;
    out[1] = a[0];
    out[2] = hd ? d[6] : 0u;
    out[3] = (uint8_t)(((a[2] & 0x0Fu) << 4) | (a[3] >> 4));
    out[4] = (uint8_t)(((a[3] & 0x0Fu) << 4) | ((a[4] >> 7) << 3) | (((a[4] >> 5) & 3u) << 1) | (ha ? 1u : 0u));
    out[5] = a[1];
    out[6] = (uint8_t)((G.vis_raw << 6) | (G.vis << 4) | (G.spd_gate ? 8u : 0u) | (hd ? 4u : 0u) | (G.lka_user_on ? 2u : 0u) | (G.lca_user_on ? 1u : 0u));
    out[7] = (uint8_t)((G.ldw_out << 5) | (G.lka_out << 2) | hands_level());
}

static uint32_t emit_dbg(uint32_t hwbuf, uint32_t h)
{
    static const uint8_t k_page[16] = { 0u, 1u, 2u, 4u, 12u, 1u, 8u, 6u, 0u, 1u, 2u, 4u, 12u, 1u, 10u, 6u };
    uint8_t s[8], out[8], seq[2] = { 0u, 0u };
    uint32_t have = rd_tx(H_3D3, s);
    uint8_t slot = (uint8_t)(LS.dbg_page & 15u);
    uint8_t page = k_page[slot];
    out[0] = (uint8_t)(((LS.dbg_cnt & 0x0Fu) << 4) | page);
    if (page == 0u) {
        for (uint32_t i = 0; i < 7u; i++) out[1u + i] = have ? s[i] : 0u;
    } else if (page == 2u) {
        dbg_spp(out);
    } else if (page == 4u) {
        dbg_line(out, EYEQ_LINE_L);
    } else if (page == 6u) {
        dbg_line(out, EYEQ_LINE_R);
    } else if (page == 8u) {
        dbg_why(out);
    } else if (page == 10u) {
        dbg_state(out, seq);
    } else if (page == 12u) {
        dbg_lane(out);
    } else {
        uint32_t f = LS.dbg_flags;
        uint32_t u_ref = (uint32_t)(LS.dbg_ref + 2048) & 0xFFFu, u_k = (uint32_t)(LS.dbg_kappa + 2048) & 0xFFFu;
        out[1] = (uint8_t)(((LS.dbg_mode & 7u) << 5) | (((f >> 7) & 1u) << 4) | (f & 0x0Fu));
        out[2] = (uint8_t)((((f >> 6) & 1u) << 7) | (((f >> 5) & 1u) << 6) | (((f >> 4) & 1u) << 5) | ((have ? ((s[4] >> 2) & 7u) : 0u) << 2) | lat_ctl_state());
        out[3] = (uint8_t)(u_ref >> 4);
        out[4] = (uint8_t)(((u_ref & 0x0Fu) << 4) | (u_k >> 8));
        out[5] = (uint8_t)u_k;
        out[6] = (uint8_t)((LS.frozen_ticks > 255u) ? 255u : LS.frozen_ticks);
        uint32_t kmh = (uint32_t)G.spd_0p01 / 100u;
        out[7] = (uint8_t)((kmh > 255u) ? 255u : kmh);
    }
    if (send_raw_ch0_frame(hwbuf, h, V2C_DBG_ID, out)) {
        LS.dbg_page = (uint8_t)((slot + 1u) & 15u);
        if (page == 10u) { LS.dbg_seq[0] = seq[0]; LS.dbg_seq[1] = seq[1]; }
        if (page == 1u) LS.dbg_cnt = (uint8_t)((LS.dbg_cnt + 1u) & 0x0Fu);
        return 1u;
    }
    return 0u;
}

/* ----------------------------------------------------------------------- 0x298  <-  FF4 0x3D4/0x3C1/0x3C2 (+0x3D8, 0x3D7), 30 ms */
/* Mk3.5 0x298 b5 = Driver Alert: [7:6] warning, [5:3] alertness 1..5 (5 = full / off), [2:1] status (0 off, 1 too slow,
 * 2 unavailable, 3 available), [0] driver switch. The FF4 camera sends the same enums in 0x3D8 b5: [7:6] status,
 * [4:3] warning, [2:0] alertness. */
static uint8_t das_b5(uint32_t have, const uint8_t *d8)
{
    if (!set_drv_alert()) return 0x28u;
    if (!have) return 0x2Bu;
    uint8_t st = (uint8_t)(d8[5] >> 6), warn = (uint8_t)((d8[5] >> 3) & 3u), lvl = (uint8_t)(d8[5] & 7u);
    if (lvl == 0u || lvl > 5u) lvl = 5u;
    if (warn == 3u || st == 0u) warn = 0u;
    return (uint8_t)((warn << 6) | (lvl << 3) | (st << 1) | 1u);
}

static uint32_t emit_298(uint32_t hwbuf, uint32_t h)
{
    zone_t z; uint8_t d8[8]; tgt_t t;
    fuse_zones(&z);
    get_3d7(&t);
    uint8_t ahb_ff4 = 0u, cam = 0u;
    uint32_t have_d8 = rd_tx(H_3D8, d8);
    if (have_d8) { ahb_ff4 = (uint8_t)((d8[7] >> 2) & 3u); cam = (uint8_t)((d8[4] >> 2) & 3u); }
    uint8_t ahb;
    if (cam >= 2u || G.daylight) ahb = 3u;
    else if (ahb_ff4 == 2u) ahb = 1u;
    else if (ahb_ff4 == 1u) ahb = 0u;
    else ahb = 3u;
    int32_t q = 512;
    if (z.valid) q = clampi(512 + (2 * z.B - 800), 1, 1022);
    uint8_t out[8];
    out[0] = (uint8_t)((q >> 8) & 3);
    out[1] = (uint8_t)q;
    out[2] = G.daylight ? 0x0Du : 0x01u;
    out[3] = 0x1Bu;
    out[4] = (uint8_t)(0xC0u | (ahb << 3));
    if (!set_ahb_on()) out[4] = 0x58u;
    out[5] = das_b5(have_d8, d8);
    if (z.valid) out[6] = tgt_is_preceding(&t, &z) ? 0x06u : 0x02u;
    else out[6] = urban_now() ? 0x08u : 0x09u;
    out[7] = z.valid ? z.dist_code : 0xF0u;
    G.cnt_298++;
    return send_raw_ch0_frame(hwbuf, h, 0x298u, out);
}

/* ----------------------------------------------------------------------- 0x1B5  <-  FF4 0x3CD (pure camera TSR) + Mk3.5 IPC LKA echo, 30 ms */
/* the camera's own hands-on request (FF4 0x3D8 b6[2:1]: 0 hands on, 1 / 2 warning levels, 3 suppressed).
 * Passed on only while the shim steers (0x0A5 mode 6) and for T_LCA_EXIT_HOLD after it: LCA is the only steering it forwards. */
static uint8_t hands_level(void)
{
    uint8_t d[8];
    if (G.lka_user_on == 0u || G.lca_user_on == 0u || (G.lka_out != 6u && !fresh_ms(G.t_lca_exit, T_LCA_EXIT_HOLD))) return 0u;
    if (!fresh_ms(G.t_140, T_140_FRESH) || !rd_tx(H_3D8, d)) return 0u;
    uint8_t v = (uint8_t)((d[6] >> 1) & 3u);
    return (v == 3u) ? 0u : v;
}

static uint32_t emit_1b5(uint32_t hwbuf, uint32_t h)
{
    uint8_t src[8], out[8];
    if (G.sw_wait != 0u || !rd_tx(H_3CD, src)) return suppress_ch0_tx(hwbuf);   /* no echo before the start case is decided */
    uint32_t init = (G.echo_init != 0u) && (age_ms(G.t_ign_on) < T_ECHO_INIT);  /* stock start phase, see T_ECHO_INIT */
    uint8_t s1 = src[3], s2 = src[4];
    uint8_t unit = (uint8_t)((src[5] >> 2) & 3u);
    if (!set_tsr_on()) { s1 = 0u; s2 = 0u; }
    if (tsr_s1(src) != 0u && set_tsr_on()) G.tsr_last_s1 = s1;
    if (G.lka_out == 6u) {
        out[0] = 0x0Du; out[1] = 0xA0u;                                       /* steering: stock always shows the gate open and both lines */
    } else if (G.spd_gate == 0u || G.spd_invalid != 0u || !fresh_ms(G.t_160, T_SPD_FRESH)) {
        out[0] = 0x00u; out[1] = 0x00u;                                       /* stock Mk3.5: 00 00 below the speed gate */
    } else {                                                                  /* gate bits b0[3:2], b1.7; line seen: b0[1:0] left, b1[6:5] right */
        out[0] = (uint8_t)(0x0Cu | (G.vis & 1u));
        out[1] = (uint8_t)(0x80u | (((G.vis >> 1) & 1u) << 5));
    }
    out[2] = (uint8_t)(0x01u | ((unit == 2u) ? 0x08u : 0x00u) | (hands_level() << 6));
    out[3] = G.lka_user_on ? 0xD7u : 0xD6u;                                   /* stock Mk3.5 IPC LKA ON/OFF echo (b3.0) */
    out[4] = 0xFAu;
    if (s1 == 251u)               { out[5] = 0x98u; out[6] = 0xFBu; }
    else if (s1 == 0u || s1 > 251u) { out[5] = 0xD8u; out[6] = 0xFFu; }
    else                          { out[5] = 0xB8u; out[6] = s1; }
    {
        uint8_t c = fresh_ms(G.t_c8, T_SET_FRESH) ? G.c8_b4 : 0xFFu;
        out[4] = (uint8_t)(0x0Au | (((c >> 7) & 1u) << 5) | (((c >> 6) & 1u) << 6) | (((c >> 2) & 1u) << 7) | (G.lca_user_on ? 0x10u : 0u));
        out[5] = (uint8_t)((out[5] & ~0x18u) | (((c >> 4) & 3u) << 3));
    }
    out[7] = (out[6] >= 1u && out[6] <= 250u && s2 >= 1u && s2 <= 250u) ? s2 : 0xFCu;
    if (init) { out[0] = 0x00u; out[1] = 0x00u; out[2] &= 0x3Fu; out[3] = 0xD4u; out[4] = 0x0Au; out[5] = 0xC0u; out[6] = 0xFFu; out[7] = 0xFCu; }
    if (!send_raw_ch0_frame(hwbuf, h, 0x1B5u, out)) return 0u;
    if (!init && G.echo_sent == 0u) { G.t_echo = OS_UPTIME_MS; G.echo_sent = 1u; }       /* starts the switch master window */
    return 1u;
}

/* ----------------------------------------------------------------------- 0x269 passive FDSM idle emulator (H_3F2, 30 ms)
 * Matches stock Focus Mk3.5 FDSM idle frame (00 00 05 29 [55|AA] 85 FF 00): CvmBrkReq=0, CvmTorqRedReq=0, CvmDemand=0xFF,
 * CvmDemandChk=(0xFF-0xFF-0)=0x00, CvmAlive toggles 0x55 <-> 0xAA every 3 frames (90 ms). Clears ABS U0235-00 & BCM U0433-68. */
static uint32_t emit_269(uint32_t hwbuf, uint32_t h)
{
    uint8_t out[8] = { 0x00u, 0x00u, 0x05u, 0x29u, 0x55u, 0x85u, 0xFFu, 0x00u };
    out[4] = G.fdsm_phase ? 0xAAu : 0x55u;
    if (send_raw_ch0_frame(hwbuf, h, 0x269u, out)) {
        if (++G.fdsm_cnt >= 3u) { G.fdsm_cnt = 0u; G.fdsm_phase ^= 1u; }
        return 1u;
    }
    return 0u;
}

/* ----------------------------------------------------------------------- 0x29A  <-  fused glare-free zones, 40 ms */
static uint32_t emit_29a(uint32_t hwbuf, uint32_t h)
{
    zone_t z; tgt_t t;
    fuse_zones(&z);
    get_3d7(&t);
    uint16_t azp = 0x8000u, elp_u = 0x8000u, azo = 0x8000u;
    uint8_t elo_u = 0x80u;
    uint8_t valid = (uint8_t)(z.valid && z.cam_ok && z.gf_mask != 0u);
    uint8_t is_prec = 0u;
    if (valid) {
        int32_t az  = 2000 - (z.A + z.C);
        int32_t elp = 2 * z.B - 800;
        int32_t elo = clampi(elp / 5, -127, 127);
        is_prec = (uint8_t)tgt_is_preceding(&t, &z);
        if (is_prec) {
            azp = (uint16_t)az;
            elp_u = (uint16_t)elp;
        } else {
            azo = (uint16_t)az;
            elo_u = (uint8_t)elo;
        }
    }
    uint8_t o[8];
    o[0] = (uint8_t)(azp >> 8);   o[1] = (uint8_t)azp;
    o[2] = (uint8_t)(elp_u >> 8); o[3] = (uint8_t)elp_u;
    o[4] = (uint8_t)(azo >> 8);   o[5] = (uint8_t)azo;
    o[6] = elo_u;
    o[7] = (uint8_t)(((is_prec ? 1u : 0u) << 6) | ((valid ? 1u : 0u) << 5) | (G.cnt_29a & 0x0Fu));
    G.cnt_29a = (uint8_t)((G.cnt_29a + 1u) & 0x0Fu);
    return send_raw_ch0_frame(hwbuf, h, 0x29Au, o);
}

/* ----------------------------------------------------------------------- 0x3D0 bump data (shared by 0x29B and 0x296) */
typedef struct { uint8_t have; uint16_t dist_cm; int16_t h_s8; uint8_t pre_dip; } bump_t;
static void get_bump(bump_t *p)
{
    uint8_t s[8];
    p->have = 0u; p->pre_dip = 0u; p->dist_cm = 0u; p->h_s8 = 0;
    if (!rd_tx(H_3D0, s)) return;
    uint32_t da = ((uint32_t)s[0] << 1) | (s[1] >> 7);
    uint32_t db = (((uint32_t)s[1] & 0x7Fu) << 2) | (s[2] >> 6);
    uint32_t ha = (((uint32_t)s[2] & 3u) << 7) | (s[3] >> 1);
    uint32_t hb = (((uint32_t)s[3] & 1u) << 8) | s[4];
    uint32_t va = (da >= 1u && da <= 509u), vb = (db >= 1u && db <= 509u);
    uint32_t d, hh;
    if (va && (!vb || da <= db)) { d = da; hh = ha; }
    else if (vb) { d = db; hh = hb; }
    else return;
    p->have = 1u;
    p->dist_cm = (uint16_t)(d * 2u);
    p->h_s8 = (int16_t)clampi(((int32_t)hh - 256) / 2, -127, 127);
    if (p->dist_cm <= 1000u && G.spd_0p01 >= 1000u && (uint32_t)p->dist_cm <= (((uint32_t)G.spd_0p01 * 2u) / 9u)) p->pre_dip = 1u;
}

/* ----------------------------------------------------------------------- 0x29B  Page 0 / Page 1, 40 ms alternating */
static uint32_t emit_29b(uint32_t hwbuf, uint32_t h)
{
    uint8_t f2[8], d3[8], d8[8], c3[8], o[8];
    uint32_t have_f2 = rd_tx(H_3F2, f2);
    uint32_t have_d3 = rd_tx(H_3D9, d3);
    uint32_t have_d8 = rd_tx(H_3D8, d8);
    uint32_t have_cd = rd_tx(H_3CD, c3);
    uint8_t qf = have_f2 ? (uint8_t)(f2[2] & 3u) : 3u;
    int32_t raw_curv = have_f2 ? ((((int32_t)f2[0] << 3) | (f2[1] >> 5))) : 0;
    int32_t raw_an   = have_f2 ? (((((int32_t)f2[1] & 0x1F) << 6) | (f2[2] >> 2))) : 0;
    int32_t raw_off  = have_f2 ? (((int32_t)f2[3] << 2) | (f2[4] >> 6)) : 0;
    int32_t raw_rate = have_f2 ? (((((int32_t)f2[4] & 0x3F) << 7) | (f2[5] >> 1))) : 0;
    uint32_t rng6 = have_f2 ? (uint32_t)(f2[6] >> 2) : 0u;
    uint32_t path_ok = have_f2 && qf != 3u && rng6 > 0u && raw_curv != 0 && raw_curv != 2047 && raw_rate != 0 && raw_rate != 8191;
    uint32_t cam_blk = have_d8 && (((d8[4] >> 2) & 3u) == 2u);
    uint32_t wx = have_cd && weather_active(c3);
    uint32_t hwy = (have_d3 && ((d3[3] >> 6) & 1u)) || (horizon_fresh() && (G.h_flags & 8u));
    uint32_t urban = urban_now();
    uint8_t alive = (uint8_t)(G.cnt_29b & 0x0Fu);
    uint8_t page = (uint8_t)(G.p29b_page & 1u);
    G.p29b_page ^= 1u;
    G.cnt_29b = (uint8_t)((G.cnt_29b + 1u) & 0x0Fu);
    for (uint32_t i = 0; i < 8u; i++) o[i] = 0u;

    int32_t c0 = 0x8000, c1 = 0x8000;
    if (path_ok) { c0 = (raw_curv - 1000) * 2; c1 = (raw_rate - 4096) / 40; }
    if ((!path_ok || rng6 == 0u || rng6 >= 63u) && horizon_fresh() && (G.h_flags & 2u) && G.h_kappa != 0x80u)
        c0 = -((int32_t)(int8_t)G.h_kappa) * 20;
    bump_t bp; get_bump(&bp);
    uint8_t pitch = bp.pre_dip ? 0xECu : 0x80u;
    uint8_t lane_valid = (uint8_t)(path_ok || (c0 != 0x8000 && !path_ok));
    uint8_t fogblk = (uint8_t)(cam_blk ? 1u : 0u);
    uint8_t common_b5 = (uint8_t)(((urban ? 1u : 0u) << 7) | ((hwy ? 1u : 0u) << 6) | (fogblk << 4) | ((lane_valid ? 1u : 0u) << 3));

    if (page == 0u) {
        uint8_t conf = path_ok ? (uint8_t)((qf == 0u) ? 100u : (qf == 1u) ? 50u : 25u) : 0u;
        o[0] = (uint8_t)((uint16_t)c1 >> 8); o[1] = (uint8_t)c1;
        o[2] = (uint8_t)((uint16_t)c0 >> 8); o[3] = (uint8_t)c0;
        o[4] = pitch;
        o[5] = common_b5;
        o[6] = conf;
        o[7] = (uint8_t)(((lane_valid ? 1u : 0u) << 7) | (0u << 6) | alive);
    } else {
        uint8_t ang_s8 = 0x80u, off_s8 = 0x80u;
        if (path_ok) {
            ang_s8 = (uint8_t)clampi((raw_an - 1000) / 4, -127, 127);
            off_s8 = (uint8_t)clampi((raw_off - 512) / 4, -127, 127);
        }
        tgt_t t; get_3d7(&t);
        uint8_t stop = (uint8_t)(have_d3 && (d3[1] & 1u));
        uint8_t yield = (uint8_t)(have_d3 && ((d3[3] >> 7) & 1u));
        uint8_t rnd = (uint8_t)((have_d3 && ((d3[1] >> 1) & 1u)) || (horizon_fresh() && (G.h_flags & 4u)));
        uint8_t div_road = (uint8_t)(have_d3 && ((d3[3] >> 6) & 1u));
        uint8_t drv_side = (uint8_t)(have_d3 && ((d3[4] >> 3) & 1u));
        uint8_t gf_mask = (uint8_t)(have_d3 ? ((d3[3] >> 2) & 3u) : 0u);
        uint8_t ext_valid = (uint8_t)(have_d3 && have_d8 && (((d8[4] >> 2) & 3u) == 0u));
        o[0] = ang_s8;
        o[1] = off_s8;
        o[2] = (uint8_t)(stop | (yield << 1) | (rnd << 2) | (div_road << 3) | (drv_side << 4) | (gf_mask << 5) | (ext_valid << 7));
        o[3] = (uint8_t)((rng6 & 0x3Fu) | ((uint32_t)qf << 6));
        o[4] = pitch;
        o[5] = common_b5;
        uint8_t ped_corner = 0u;
#if MK35_PED_CORNER_LIGHT
        ped_corner = (uint8_t)(!G.daylight && tgt_is_ped(&t) && t.dist_dm <= 400u);
#endif
        o[6] = (uint8_t)((G.wiper_on & 1u) | ((wx ? 1u : 0u) << 1) | (ped_corner << 2) | ((G.daylight ? 1u : 0u) << 3)
                       | ((path_ok ? 1u : 0u) << 5) | (1u << 6));
        o[7] = (uint8_t)((path_ok ? 0x80u : 0u) | (1u << 6) | alive);
    }
    return send_raw_ch0_frame(hwbuf, h, 0x29Bu, o);
}

/* ----------------------------------------------------------------------- 0x296  FF4 extra telemetry & alerts (3 rotating pages), 50 ms */
static uint32_t emit_296(uint32_t hwbuf, uint32_t h)
{
    uint8_t c3[8], d3[8], d8[8], o[8];
    uint32_t have_cd = rd_tx(H_3CD, c3), have_d3 = rd_tx(H_3D9, d3), have_d8 = rd_tx(H_3D8, d8);
    tgt_t t; get_3d7(&t);
    bump_t bp; get_bump(&bp);
    uint32_t spd = G.spd_0p01;
    uint8_t wrong_way = (uint8_t)(have_cd && (c3[6] & 1u));
    uint8_t stop_scn = (uint8_t)(have_d3 && (d3[1] & 1u));
    uint8_t stop_warn = (uint8_t)(stop_scn && spd >= 500u);
    uint8_t ped_warn = (uint8_t)(tgt_is_ped(&t) && t.ttc_raw > 0u && t.ttc_raw < 127u && t.ttc_raw <= 40u);
    uint8_t bump_ahead = bp.have;
    uint8_t defog = (uint8_t)(have_d8 && ((d8[4] >> 4) & 1u));
    uint8_t wx = (uint8_t)(have_cd && weather_active(c3));
    uint8_t page = G.p296_page;
    G.p296_page = (uint8_t)((page >= 2u) ? 0u : (page + 1u));
    uint8_t cnt = (uint8_t)(G.cnt_296 & 0x0Fu);
    G.cnt_296 = (uint8_t)((cnt + 1u) & 0x0Fu);
    for (uint32_t i = 0; i < 8u; i++) o[i] = 0u;
    o[0] = (uint8_t)((page << 6) | (wrong_way << 5) | (stop_warn << 4) | (ped_warn << 3) | (bump_ahead << 2) | (defog << 1) | wx);
    o[1] = (uint8_t)(((urban_now() ? 1u : 0u) << 7) | ((ccm_online() ? 1u : 0u) << 6) | ((horizon_fresh() ? 1u : 0u) << 5)
                   | (((G.sod_have && !G.sod_lost) ? 1u : 0u) << 4) | cnt);
    if (page == 0u) {
        uint32_t dm05 = t.have ? (uint32_t)t.dist_dm / 5u : 0u;
        o[2] = (uint8_t)(t.have ? ((t.conf == 3u) ? t.cls : 0u) : 0u);
        o[3] = (uint8_t)((dm05 > 255u) ? 255u : dm05);
        o[4] = (uint8_t)clampi(t.lat_dm, -127, 127);
        o[5] = (uint8_t)(t.have ? ((t.ttc_raw >= TTC_NONE_RAW) ? 255u : t.ttc_raw) : 255u);
        uint32_t bd = (uint32_t)bp.dist_cm / 5u;
        o[6] = bp.have ? (uint8_t)((bd > 254u) ? 254u : bd) : 0xFFu;
        o[7] = (uint8_t)(int8_t)bp.h_s8;
    } else if (page == 1u) {
        uint8_t type = 0u, xd = 0xFFu, sup = 0u, iacc = 0u;
        uint8_t s1 = have_cd ? (uint8_t)tsr_s1(c3) : 0u;
        if (wrong_way) type = 5u;
        else if (stop_scn) type = 2u;
        else if (have_d3 && ((d3[3] >> 7) & 1u)) type = 3u;
        else if ((have_d3 && ((d3[1] >> 1) & 1u)) || (horizon_fresh() && (G.h_flags & 4u))) type = 4u;
        else if (horizon_fresh() && (G.h_flags & 2u) && G.h_curve_d2 != 255u) type = 6u;
        else if (s1 != 0u) type = 1u;
        if (type == 6u) { xd = G.h_curve_d2; }
        else if (type == 4u && horizon_fresh() && G.h_next_d2 != 255u) { xd = G.h_next_d2; }
        if (have_cd) sup = (uint8_t)((c3[6] >> 1) & 7u);
        if (have_d3) iacc = d3[2];
        o[2] = type; o[3] = xd; o[4] = sup; o[5] = iacc;
        o[6] = (horizon_fresh() && G.h_next_lim != 0u) ? G.h_next_lim : 0u;
        o[7] = (horizon_fresh() && G.h_next_d2 != 255u) ? G.h_next_d2 : 0xFFu;
    } else {
        o[2] = (uint8_t)G.rx_mk35_total; o[3] = (uint8_t)(G.rx_mk35_total >> 8);
        o[4] = G.seen_mask;
        o[5] = G.sh_decel_max; o[6] = G.sh_events;
        o[7] = (uint8_t)(OS_UPTIME_MS / 1000u);
    }
    return send_raw_ch0_frame(hwbuf, h, 0x296u, o);
}

/* ----------------------------------------------------------------------- ACC presence frames (only while the Ch1 CCM is online) */
#define ACC_PRED_RQ_MIN 150u
#define ACC_PRED_RQ_MAX 610u
#define ACC_ABT_IDLE    5124u
#define CM_IDLE         5128u

typedef struct { uint16_t pred, rq, trg, abt; uint8_t prchg, decel; } acc_req_t;

static void acc_idle_req(acc_req_t *r) { r->pred = 500u; r->rq = 0u; r->trg = 0u; r->abt = ACC_ABT_IDLE; r->prchg = 0u; r->decel = 0u; }

static uint16_t acc_clamp(uint16_t v, uint16_t lo, uint16_t hi) { return (v < lo) ? lo : ((v > hi) ? hi : v); }

static uint16_t acc_brk_floor(uint16_t v)
{
    int32_t d;
    if (v <= 500u) d = -500; else if (v >= 1200u) d = -350; else d = -607 + (int32_t)(((uint32_t)v * 219u) >> 10);
    return (uint16_t)((((uint32_t)(2000 + d)) * 100u + 19u) / 39u);
}

static uint32_t acc_decode(const uint8_t *s, acc_req_t *r)
{
    if (((s[6] & 0x20u) != 0u) || ((s[4] & 0x80u) != 0u)) return 0u;
    uint16_t abt  = (uint16_t)(((uint16_t)(s[0] & 0x1Fu) << 8) | s[1]);
    uint16_t pred = (uint16_t)(((uint16_t)(s[2] & 3u) << 8) | s[3]);
    uint16_t trg  = (uint16_t)(((uint16_t)(s[4] & 1u) << 8) | s[5]);
    uint16_t rq   = (uint16_t)(((uint16_t)(s[6] & 3u) << 8) | s[7]);
    if (abt >= 0x1FFEu || pred == 0x3FFu || rq == 0x3FFu || trg == 0x1FFu) return 0u;
    uint16_t floor_raw = acc_brk_floor(G.spd_0p01);
    r->pred = acc_clamp(pred, ACC_PRED_RQ_MIN, ACC_PRED_RQ_MAX);
    r->rq = (rq == 0u) ? 0u : acc_clamp(rq, ACC_PRED_RQ_MIN, ACC_PRED_RQ_MAX);
    /* Full 9-bit AccTargetSpeed (0.5 km/h/LSB, max 255.0 km/h) */
    r->trg = (trg > 510u) ? 510u : trg;
    r->abt = (abt < floor_raw) ? floor_raw : abt;
    r->prchg = (uint8_t)((s[6] >> 6) & 1u);
    r->decel = (uint8_t)((((s[6] >> 7) & 1u) != 0u) && (r->abt < ACC_ABT_IDLE));
    return 1u;
}

static uint32_t acc_gate_open(void)
{
    /* Explicitly require !cc_normal and fresh valid 0x160 speed */
    return ign_live() && ccm_online() && (G.pcm_acc_state == 5u) && !G.cc_normal
           && fresh_ms(G.t_1a0, T_PCM_FRESH) && (G.spd_invalid == 0u) && fresh_ms(G.t_160, T_SPD_FRESH);
}

static uint8_t fcw_update(void)
{
    uint8_t c3[8], d3[8], s18a[8];
    tgt_t t; get_3d7(&t);
    uint32_t want = 0u;
    if (rd_tx(H_18A, s18a)) want = (uint32_t)((s18a[1] & 1u) | ((s18a[5] >> 7) & 1u));
    if (rd_tx(H_3CD, c3) && (c3[6] & 1u)) want = 1u;
    if (tgt_is_ped(&t) && t.ttc_raw > 0u && t.ttc_raw <= 40u) want = 1u;
    if (rd_tx(H_3D9, d3) && (d3[1] & 1u) && G.spd_0p01 >= 4000u) want = 1u;
    if (want) {
        if (G.t_fcw_start == 0u) G.t_fcw_start = OS_UPTIME_MS;
        G.fcw_active = (uint8_t)(age_ms(G.t_fcw_start) <= T_FCW_MAX);
    } else {
        G.t_fcw_start = 0u;
        G.fcw_active = 0u;
    }
    return G.fcw_active;
}

static uint32_t emit_250(uint32_t hwbuf, uint32_t h, const acc_req_t *r)
{
    uint8_t o[8];
    o[0] = (uint8_t)(r->pred >> 8); o[1] = (uint8_t)r->pred;
    o[2] = (uint8_t)(r->rq >> 8);   o[3] = (uint8_t)r->rq;
    /* 9-bit AccTargetSpeed MSB in o[4].0 */
    o[4] = (uint8_t)((r->trg >> 8) & 1u); o[5] = (uint8_t)r->trg; o[6] = 0x37u;
    o[7] = G.acc_alive_phase ? 0xAAu : 0x55u;
    if (++G.acc_alive_cnt >= 5u) { G.acc_alive_cnt = 0u; G.acc_alive_phase ^= 1u; }
    return send_raw_ch0_frame(hwbuf, h, 0x250u, o);
}

static uint32_t emit_1a8(uint32_t hwbuf, uint32_t h, const acc_req_t *r, uint8_t pcm_active, uint8_t ff4_cancel)
{
    uint16_t v = G.spd_0p01;
    if (G.acc_deny == 0u && v < 600u) G.acc_deny = 1u;
    else if (v < 600u) G.acc_deny = 1u;
    else if (v >= 1400u) G.acc_deny = 0u;
    else if (G.t_160 == 0u) G.acc_deny = 1u;
    uint8_t o[8];
    uint8_t fcw = fcw_update();
    o[0] = (uint8_t)((G.cc_normal ? 0x00u : 0x20u) | ((pcm_active || G.acc_deny) ? 0x01u : 0x02u) | (fcw ? 0x10u : 0x00u));
    /* Forward FF4 AccCancl/AccDeny onto b1.0 (AccCancelRq) when PCM is active */
    o[1] = (uint8_t)(0xEAu | G.acc_deny | ((pcm_active && ff4_cancel) ? 1u : 0u));
    o[3] = (uint8_t)(0xBBu | (r->prchg ? 0x40u : 0x00u));
    o[4] = (uint8_t)(0x14u | (r->decel ? 0x80u : 0x00u));
    o[5] = 0x08u;
    o[6] = (uint8_t)(0x80u | ((r->abt >> 8) & 0x1Fu));
    o[7] = (uint8_t)r->abt;
    o[2] = (uint8_t)~((uint8_t)((o[4] & 0x1Fu) + o[5] + ((o[3] >> 2) & 1u)));
    return send_raw_ch0_frame(hwbuf, h, 0x1A8u, o);
}

static uint32_t emit_040(uint32_t hwbuf, uint32_t h, const uint8_t *s18a, uint8_t engaged)
{
    uint8_t o[8];
    uint8_t follow = (uint8_t)(engaged && s18a != (const uint8_t *)0 && ((s18a[2] >> 1) & 1u));
    o[0] = 0x00u; o[1] = 0x00u; o[2] = 0x00u; o[3] = 0x20u;
    o[4] = (uint8_t)(0x62u | (3u << 2) | (follow ? 0x80u : 0x00u));
    o[5] = 0x11u; o[6] = 0x11u; o[7] = 0x00u;
    return send_raw_ch0_frame(hwbuf, h, 0x040u, o);
}

static void shadow_cmbb(void)
{
    uint8_t s[8];
    if (!rd_tx(H_187, s)) return;
    uint8_t brk = (uint8_t)((s[1] >> 7) & 1u);
    uint16_t raw = (uint16_t)((((uint16_t)(s[1] & 0x1Fu)) << 8) | s[2]);
    if (brk && raw >= 1u && raw <= 5127u) {
        uint32_t dec = (((uint32_t)(CM_IDLE - raw)) * 39u + 500u) / 1000u;
        if (dec > 255u) dec = 255u;
        if (dec > G.sh_decel_max) G.sh_decel_max = (uint8_t)dec;
        if (G.sh_brk_prev == 0u && G.sh_events < 255u) G.sh_events++;
        if (G.sh_raw_min == 0u || raw < G.sh_raw_min) G.sh_raw_min = raw;
        G.sh_brk_prev = 1u;
    } else {
        G.sh_brk_prev = 0u;
    }
}

static uint32_t acc_tx(uint32_t hwbuf, uint32_t h)
{
    uint8_t s186[8], s18a[8];
    acc_req_t req;
    if (G.foreign_acc != 0u) { G.acc_ff4_rq = 0u; G.ff4_cancel = 0u; return suppress_ch0_tx(hwbuf); }
    acc_idle_req(&req);
    uint32_t gate = acc_gate_open();
    uint32_t have186 = rd_tx(H_186, s186);
    uint32_t have18a = rd_tx(H_18A, s18a);
    uint8_t ff4_cancel = (uint8_t)(have186 && (((s186[6] & 0x20u) != 0u) || ((s186[4] & 0x80u) != 0u)));
    G.ff4_cancel = ff4_cancel;
    uint32_t live = (uint32_t)(gate && have186 && acc_decode(s186, &req));
    if (!live) acc_idle_req(&req);
    G.acc_ff4_rq = (uint8_t)(live && req.rq != 0u);
    if (h == H_186) return emit_250(hwbuf, h, &req);
    if (h == H_187) { shadow_cmbb(); return emit_1a8(hwbuf, h, &req, (uint8_t)gate, ff4_cancel); }
    return emit_040(hwbuf, h, have18a ? s18a : (const uint8_t *)0, (uint8_t)live);
}

/* ======================================================================= TX hook */
__attribute__((section(".text.tx_gate_c")))
uint32_t tx_gate_c(uint32_t ch, uint32_t hwbuf, uint32_t tx_handle)
{
    if (ch == 1u) {                                        /* inject vehicle VIN on Ch1 0x005/0x006/0x007 (clears CCM U3002-62) */
        static const uint8_t k_vin[17] = K_VIN_BYTES;
        uint32_t psw = stock_get_psw();
        di();
        for (uint32_t i = 0; i < 8u; i++) { TB_CH1_005[i] = k_vin[i]; TB_CH1_006[i] = k_vin[8u + i]; }
        TB_CH1_007[0] = k_vin[16];
        ei_if(psw);
        return stock_can_tx_hw(ch, hwbuf, tx_handle);
    }
    if ((ch != 0u) || (tx_handle <= 1u)) {                 /* UDS + Debug: straight through */
        return stock_can_tx_hw(ch, hwbuf, tx_handle);
    }
    if (!gate_is_active()) {
        return suppress_ch0_tx(hwbuf);
    }
#if MK35_FAULT_INJECT
    __asm__ volatile (".short 0x0040\n");                   /* architectural RIE: FEIC=0x60 right when grace ends */
#endif
    sod_watch();
    /* KL30 ignition sleep gate: silent until valid 0x0C8 RUN arrives, and immediately silent on NOT RUN or 0x0C8 timeout */
    if (ign_is_off()) {
        lca_v3b_reset(&G.lca);
        lane_reset();
        return suppress_ch0_tx(hwbuf);
    }
    switch (tx_handle) {
    case H_3D3:                                            /* 20 ms carrier -> 0x0A5 */
        if (!ign_live() || G.t_160 == 0u || age_ms(G.t_160) > (T_SPD_FRESH + 500u)) { lca_v3b_reset(&G.lca); lane_reset(); return suppress_ch0_tx(hwbuf); }
        return emit_0a5(hwbuf, tx_handle);
    case H_3D7: return emit_dbg(hwbuf, tx_handle);          /* 50 ms carrier -> debug mirror (pages 0,1,2,4,0,1,8|10,6) */
    case H_3F2: return emit_269(hwbuf, tx_handle);          /* 30 ms carrier -> passive FDSM 0x269 idle frame */
    case H_3D4: return emit_298(hwbuf, tx_handle);          /* 30 ms */
    case H_3CA: return emit_1b5(hwbuf, tx_handle);          /* 30 ms */
    case H_3C1: return emit_29a(hwbuf, tx_handle);          /* 40 ms */
    case H_3C2: return emit_29b(hwbuf, tx_handle);          /* 40 ms, alternating pages */
    case H_3D0: return emit_296(hwbuf, tx_handle);          /* 50 ms, rotating pages */
    case H_186: case H_187: case H_18A:
        if (!ccm_online()) {
            if (tx_handle == H_187) shadow_cmbb();
            return suppress_ch0_tx(hwbuf);
        }
        if (!ign_live()) return suppress_ch0_tx(hwbuf);
        return acc_tx(hwbuf, tx_handle);
    default:                                               /* NEVER leak raw FF4 frames onto Ch0 */
        return suppress_ch0_tx(hwbuf);
    }
}

/* ---- V3B: record 9 (camera alignment) reader for the EyeQ start message.
 * Replaces the stock NVM reads at 0x9CBE4 (nominal pitch field) and 0x8A6CA (angle block). If the stored pitch is further than
 * LIMIT_PX from the row's nominal pitch, the LOCAL copy is marked "not calibrated"; stock code then takes its own factory path
 * (nominal pitch, yaw 0). NVM is never written. The self-calibration and service calibration code is not touched. */
uint32_t align_read_c(uint32_t rec, uint8_t *dst, uint32_t len);
#define LIMIT_PX 30                                  /* 1.22 deg */
#define ALIGN_LEN 0x7Cu
typedef uint32_t (*nvm_read_t)(uint32_t rec, uint8_t *dst, uint32_t len);
typedef uint32_t (*row_t)(void);
__attribute__((noinline, used, section(".align_read")))
uint32_t align_read_c(uint32_t rec, uint8_t *dst, uint32_t len)
{
    uint32_t r = ((nvm_read_t)0x00032B22u)(rec, dst, len);
    if (rec == 9u && len == ALIGN_LEN && (dst[0x19] & 1u) != 0u) {
        uint32_t row = ((row_t)0x0009D720u)() & 0xFFu;
        uint32_t base = 0x002A0000u;
        __asm__ ("" : "+r" (base));                    /* gas silently truncates offsets > 16 bit: keep the base in a register */
        int32_t raw = *(const volatile int32_t *)(base + row * 0x88u + 0xBCu);        /* rad * 65536 */
        int32_t nom = (raw * 1410) / 65536;                                          /* px, 24.615 px/deg */
        int32_t d = (int32_t)*(const int16_t *)(dst + 0x0C) - nom;
        if (d > LIMIT_PX || d < -LIMIT_PX) dst[0x19] &= (uint8_t)~1u;
    }
    return r;
}

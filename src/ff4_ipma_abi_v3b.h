/* FF4 IPMA N1BT-14F397-AS (V2U) ABI for the Unified Mk3.5 firmware. */
#ifndef FF4_IPMA_ABI_V2U_H
#define FF4_IPMA_ABI_V2U_H
#include <stdint.h>

#ifndef MK35_FAULT_INJECT
#define MK35_FAULT_INJECT 0
#endif

#define GATE_MAGIC        0x4D4B4749u   /* "MKGH" (V2U / N1BT-14F397-AS state layout) */
#define GATE_GRACE_MS     2000u
#define GATE_RAM_BASE     0xFEBEE000u
#define GATE_RAM_END      0xFEBEEFFFu

/* ---- stock functions (linker absolute symbols) ---- */
extern uint32_t stock_can_rx_common(uint32_t ch);
extern uint32_t stock_can_rx_ind(uint32_t slot);
extern uint32_t stock_can_tx_hw(uint32_t ch, uint32_t hwbuf, uint32_t tx_handle);
extern uint32_t stock_get_psw(void);

/* 1.000 ms OS uptime counter (OSTM0 ISR, IRQ 84) */
#define OS_UPTIME_MS      (*(volatile uint32_t *)0xFEBE30E4u)

/* sticky post-fault indicators (valid before CAN goes online) */
#define REG_FEIC          (*(volatile uint32_t *)0xFEBE4400u)
#define REG_SYSERR        (*(volatile uint8_t  *)0xFEBE312Du)
#define REG_RSTCAUSE      (*(volatile uint32_t *)0xFEBE30D0u)
#define REG_BISTFAIL      (*(volatile uint32_t *)0xFEBF0014u)
#define FAULT_REC_MAGIC   (*(volatile uint32_t *)0xFEBF0054u)   /* 0x11335577 */
#define FAULT_REC_FEIC    (*(volatile uint32_t *)0xFEBF006Cu)
#define FAULT_REC_S1      (*(volatile uint32_t *)0xFEBF0070u)   /* 0x96C396C3 */
#define FAULT_REC_S2      (*(volatile uint32_t *)0xFEBF0074u)   /* 0x96C396C3 */

/* ---- stock CAN driver state ---- */
#define CAN_CH_STATE_FLAGS   ((volatile uint8_t  *)0xFEBE9234u)
/* stock TX scheduler per-handle (idx = handle-2) MDT/wait counter: 0xFF = waiting for a TX-complete that a dropped frame never delivers */
#define IL_RX_PENDING_CH0    (*(volatile uint8_t *)0xFEBE9350u)
#define SCHED_MDT_CNT        ((volatile uint8_t *)0xFEBE14C9u)
#define CAN_TX_BUSY_SLOT_TBL ((volatile uint16_t *)0xFEBE9246u)
/* RX mailbox copy made by FUN_00059484 (ID/PTR/DF0/DF1) at 0xFEBE92A8 + (ch << 4); ch0 = ID 92A8, PTR 92AC, DATA 92B0 */
#define RX_MBOX_BASE(ch)     (0xFEBE92A8u + ((uint32_t)(ch) << 4))
#define RX_MBOX_ID(ch)       (*(volatile uint32_t *)RX_MBOX_BASE(ch))
#define RX_MBOX_PTR(ch)      (*(volatile uint32_t *)(RX_MBOX_BASE(ch) + 4u))
#define RX_MBOX_DATA(ch)     ((const volatile uint8_t *)(RX_MBOX_BASE(ch) + 8u))

/* ---- stock ROM tables ---- */
#define TX_BASE_IDX_TBL      ((const volatile uint32_t *)0x0001A918u)
#define TX_HWBUF_OFF_TBL     ((const volatile uint16_t *)0x0001A8DCu)
#define CH_HW_MAP_TBL        ((const volatile uint8_t  *)0x0001A8EAu)
#define CAN_TX_DATA_PTR_TBL  ((const volatile uint32_t *)0x0001ADFCu)   /* by TX handle: pointer to the FF4 TX payload (READ ONLY for us) */

/* ---- RSCAN0 transmit buffers / control ---- */
#define RSCAN0_TMID(b)    (*(volatile uint32_t *)(0xFFD00600u + ((b) * 0x10u)))
#define RSCAN0_TMPTR(b)   (*(volatile uint32_t *)(0xFFD00604u + ((b) * 0x10u)))
#define RSCAN0_TMDF0(b)   (*(volatile uint32_t *)(0xFFD00608u + ((b) * 0x10u)))
#define RSCAN0_TMDF1(b)   (*(volatile uint32_t *)(0xFFD0060Cu + ((b) * 0x10u)))
#define RSCAN0_TMC_BASE   0xFFD00250u

/* ---- FF4 ch0 TX handles (CanTxId0 order) ---- */
#define H_76C 0u
#define H_70E 1u
#define H_3F2 2u
#define H_3D9 3u
#define H_3D7 4u
#define H_3D4 5u
#define H_3D3 6u
#define H_3D0 7u
#define H_3C2 8u
#define H_3C1 9u
#define H_3E5 10u
#define H_3D8 11u
#define H_3CD 12u
#define H_3CA 13u
#define H_18A 14u
#define H_187 15u
#define H_186 16u

/* ---- FF4 ch0 RX handles (dedicated buffers; handle number = MASTER column "handle") and their RAM buffers ---- */
#define RH_4B0 0x02u
#define RH_44C 0x08u
#define RH_43A 0x0Au
#define RH_420 0x10u
#define RH_41E 0x11u
#define RH_417 0x12u
#define RH_40A 0x14u
#define RH_3E0 0x17u
#define RH_23A 0x20u
#define RH_216 0x23u
#define RH_200 0x27u
#define RH_178 0x2Au
#define RH_167 0x2Bu
#define RH_07D 0x33u
#define RB_4B0 ((volatile uint8_t *)0xFEBDF2F0u)
#define RB_44C ((volatile uint8_t *)0xFEBDF3A4u)
#define RB_43A ((volatile uint8_t *)0xFEBDF384u)
#define RB_420 ((volatile uint8_t *)0xFEBDF3CCu)
#define RB_41E ((volatile uint8_t *)0xFEBDF2E0u)
#define RB_417 ((volatile uint8_t *)0xFEBDF3B4u)
#define RB_40A ((volatile uint8_t *)0xFEBDF498u)
#define RB_3E0 ((volatile uint8_t *)0xFEBDF310u)
#define TB_CH1_005 ((volatile uint8_t *)0xFEBDF4E8u)
#define TB_CH1_006 ((volatile uint8_t *)0xFEBDF4E0u)
#define TB_CH1_007 ((volatile uint8_t *)0xFEBDF3D4u)
#define RB_23A ((volatile uint8_t *)0xFEBDF2C8u)
#define RB_216 ((volatile uint8_t *)0xFEBDF2E8u)
#define RB_200 ((volatile uint8_t *)0xFEBDF360u)
#define RB_178 ((volatile uint8_t *)0xFEBDF318u)
#define RB_167 ((volatile uint8_t *)0xFEBDF328u)
#define RB_07D ((volatile uint8_t *)0xFEBDFBA8u)
#define RH_438 0x0Bu
#define RH_430 0x0Du
#define RH_416 0x13u
#define RH_3CC 0x18u
#define RH_3C3 0x19u
#define RH_3B3 0x1Au
#define RH_3A7 0x1Bu   /* SODR */
#define RH_3A6 0x1Cu   /* SODL */
#define RH_334 0x1Du
#define RH_230 0x21u
#define RH_217 0x22u
#define RH_213 0x24u
#define RH_204 0x25u
#define RH_202 0x26u
#define RH_165 0x2Cu
#define RH_092 0x2Du
#define RH_091 0x2Eu
#define RH_085 0x2Fu
#define RH_083 0x30u
#define RH_082 0x31u
#define RH_07E 0x32u
#define RH_077 0x34u
#define RH_076 0x35u

#define RB_438 ((volatile uint8_t *)0xFEBDF378u)
#define RB_430 ((volatile uint8_t *)0xFEBDF308u)
#define RB_416 ((volatile uint8_t *)0xFEBDF2D8u)
#define RB_3CC ((volatile uint8_t *)0xFEBDF3B0u)
#define RB_3C3 ((volatile uint8_t *)0xFEBDF370u)
#define RB_3B3 ((volatile uint8_t *)0xFEBDF2F8u)
#define RB_3A7 ((volatile uint8_t *)0xFEBDF358u)
#define RB_3A6 ((volatile uint8_t *)0xFEBDF39Cu)
#define RB_334 ((volatile uint8_t *)0xFEBDF38Cu)
#define RB_230 ((volatile uint8_t *)0xFEBDF338u)
#define RB_217 ((volatile uint8_t *)0xFEBDF4A0u)
#define RB_213 ((volatile uint8_t *)0xFEBDF2D0u)
#define RB_204 ((volatile uint8_t *)0xFEBDF32Cu)
#define RB_202 ((volatile uint8_t *)0xFEBDF330u)
#define RB_165 ((volatile uint8_t *)0xFEBDF320u)
#define RB_092 ((volatile uint8_t *)0xFEBDFBB0u)
#define RB_091 ((volatile uint8_t *)0xFEBDF340u)
#define RB_085 ((volatile uint8_t *)0xFEBDFBB4u)
#define RB_083 ((volatile uint8_t *)0xFEBDE3C8u)
#define RB_082 ((volatile uint8_t *)0xFEBDF3C0u)
#define RB_07E ((volatile uint8_t *)0xFEBDF3B8u)
#define RB_077 ((volatile uint8_t *)0xFEBDFBACu)
#define RB_076 ((volatile uint8_t *)0xFEBDF2E4u)

/* V2Z: stock receive snapshots of the EyeQ messages (written by FUN_0005539c, payload after the 4-byte DASP header). READ ONLY. */
#define EYEQ_SPP            0xFEBE6708u                     /* 0xA5 lane planner output, 0x24 bytes */
#define EYEQ_ROAD           0xFEBE82DCu                     /* 0xE0 road data, 0x1FC bytes; +0x14 frame number */
#define EYEQ_LINE_L         (EYEQ_ROAD + 0x0BCu)            /* host lane left / right line block, 0x28 bytes */
#define EYEQ_LINE_R         (EYEQ_ROAD + 0x160u)
#define EYEQ_ROAD_FLAGS     (EYEQ_ROAD + 0x1B0u)            /* +0 not named, +1/+2 left/right ambiguity, +3 construction area, +4/+6 left/right prediction kind (7 bits) */
#define EYEQ_APPDIAG        0xFEBE6628u                     /* 0xA1 application diagnosis, 0x40 bytes; +0x12 == 1: self-calibration valid, +0x18/+0x1A its s16 angles in pixels (24.615 = 1 deg), +0x20..0x3F image obstacles */
#define EYEQ_VISFN          0xFEBE6680u                     /* 0xE3 vision functions, 0x38 bytes; +0x30 u32 fault word, +0x34 "image not reliable" */
#define HOST_VISION_FLAGS   (*(volatile uint16_t *)0xFEBD2DB4u)   /* bit 6: the host clears the two LKA lines (0x21EFC), bit 7: vision usable */
#define EYEQ_VISION_STATE   (*(volatile uint32_t *)0xFEBD2CACu)   /* 2 = normal operation */
#define EYEQ_RX_SEQ(i)      (*(volatile uint8_t *)(0xFEBE4B40u + (i)))   /* expected next DASP counter: moves with every message */

/* Mk3.5 HS-CAN IDs subscribed in CanRxId0[1..22] (CanRxId0[0] = 0x04BF is the boot loopback self-test: NEVER touched) */
#define MK35_RX_SLOTS 22u

/* V2C LCA law state. */
typedef struct {
    int32_t  ref_filt;           /* lca_ref_filt */
    uint16_t frozen_ticks;       /* identical-0x3D3 counter (saturating; trip at > 30) */
    uint8_t  cnt;                /* 0x0A5 alive counter */
    uint8_t  prev_valid;         /* prev_3d3 is not None */
    uint8_t  active;             /* 1 while mode 6 is engaged (avail == 3 only) */
    uint8_t  prev3d3[8];
    /* debug mirror (not part of the law) */
    int16_t  dbg_ref, dbg_kappa; /* last 0x0A5 LaRefAng / LaCurvature (signed LSB) */
    uint8_t  dbg_mode, dbg_flags, dbg_page, dbg_cnt;
    uint8_t  dbg_seq[2];         /* 0xA1 / 0xE3 message counters at the previous page 10 (fills former padding) */
    uint32_t t_ff_dbg;           /* stuck-scheduler timestamp for the debug carrier (handle 4) */
} lca_v2c_state_t;

/* inputs of one 20 ms LCA tick */
typedef struct {
    uint8_t  src[8];
    uint16_t spd_0p01;
    uint8_t  spd_valid, pscm_avail, pscm_deny, pscm_fresh, src_present, ldw_intns;
} lca_v2c_in_t;

typedef struct {
    /* ---- 2A-compatible head (offsets 0..35) ---- */
    uint32_t magic;
    uint32_t safe_mode;
    uint32_t fault_feic;
    uint32_t fault_syserr;
    uint32_t fault_rst;
    uint32_t fault_bist;
    uint32_t rx_mk35_total;
    uint32_t last_rx_ms;
    uint8_t  seen_mask;          /* b0 0x0C8, b1 0x160, b2 0x010, b3 0x140, b4 0x3A2, b5 0x3EA, b6 0x1A0, b7 0x080 */
    uint8_t  hb_seq;
    uint8_t  pad_head[2];

    /* ---- last-seen timestamps, OS_UPTIME_MS (0 = never) ---- */
    uint32_t t_c8, t_160, t_080, t_1a0, t_030, t_140, t_3a2, t_3ea, t_270, t_ch1_ccm, t_foreign, t_3d3_prev;
    uint32_t t_tsr, t_zone_change, t_fcw_start, t_sod_lost_chk;

    /* ---- vehicle state ---- */
    uint16_t spd_0p01;           /* Mk3.5 0x160 speed, 0.01 km/h (last valid) */
    uint16_t yaw_comp_raw;       /* 0x180 AbsYawRate raw (0x0800 neutral) */
    uint16_t la_raw_ff4;         /* converted long accel (FF4 0x092 scale) */
    uint16_t lat_raw_ff4;
    uint16_t last_la_raw;        /* last VALID Mk3.5 0x160 long accel raw (10 bit) */
    uint16_t setspd_raw;         /* 0x200 {b6.0,b7}, 0.5 km/h */
    uint16_t amb_raw;            /* 0x270 AmbientTemp 10 bit raw (0.25 C, -128) */
    uint16_t cc_btn_raw;
    int16_t  steer_0p1;
    uint8_t  spd_invalid, la_invalid, lat_invalid;
    uint8_t  reverse_gear, brake_pressed, gear_cur, park_brake;
    uint8_t  high_beam_active, hb_drum_2e0, knob, daylight;
    uint8_t  turn_signal, wiper_on, pcm_acc_state, acc_brk_actv;
    uint8_t  btn_set_inc, btn_resume, btn_onoff;
    uint8_t  ign_seen, ign_run;
    uint8_t  c8_b4;              /* last 0x0C8 b4 (IPC menu code + LKA level request) */
    uint8_t  foreign_acc;

    /* ---- SYNC3 driver-assist settings (defaults = everything ON), refreshed by 0x030 / 0x0C8 */
    uint8_t  set_ahb_on, set_tsr_on, set_acb_on, set_pca_on, set_fcw_sens, set_drv_alert;
    uint8_t  set_lka_mode, set_lka_sens, set_ldw_intns;
    uint8_t  set30_b2, set30_b4, set30_b6, set_have;

    /* ---- 0x3EA SYNC3 ADAS horizon ---- */
    uint8_t  h_alive, h_flags, h_cur_lim, h_next_lim, h_kappa, h_curve_d2, h_next_d2, h_have;

    /* ---- BLIS 0x3A2 bridge ---- */
    uint8_t  sod_have, sod_lost, sod_valid_cnt, sod_bad_cnt;

    /* ---- FF4 CCM (ch1) ---- */
    uint8_t  ccm_seen;

    /* ---- TX-side state ---- */
    int32_t  lca_ref_filt;
    uint8_t  lca_cnt, acc_alive_cnt, acc_alive_phase, acc_deny;
    uint8_t  cnt_298, cnt_29a, cnt_29b, p29b_page;
    uint8_t  cnt_296, p296_page, fcw_active, pscm_avail;
    uint8_t  zone_prev[24];      /* previous 0x3D4/0x3C1/0x3C2 payloads (frozen-data watchdog) */
    uint8_t  tsr_last_s1, pscm_deny, lca_frz_cnt, tsr_pad0;

    /* ---- shadow CMbB (never forwarded) ---- */
    uint8_t  sh_brk_prev, sh_decel_max, sh_events, sh_pad;
    uint16_t sh_raw_min;
    uint16_t sh_pad2;
    uint32_t tx_count;           /* diagnostic: operational frames sent */
    uint32_t t_ff[9];            /* stuck-scheduler detector timestamps (carrier handles h5..h9, h13, h14..h16) */
    uint8_t  d3_prev[8];         /* V2B leftover (unused, kept for offset stability) */
    lca_v2c_state_t lca;         /* LCA law state */
    uint8_t  pscm_rc_seen, pscm_rc_prev, pscm_rc_same, pscm_rc_pad;  /* 0x140 rolling-counter replay/freeze guard */
    /* ---- V2U: IPC LKA + FDSM 0x269 + ACC PrplTqMnSat/CcStat=5 + 0x2D0 ABS feedback + ff4_cancel + odo ---- */
    uint8_t  lka_user_on, fdsm_cnt, fdsm_phase, fdsm_pad;
    uint32_t t_ff_fdsm;
    uint8_t  cc_normal, acc_ff4_rq, ff4_cancel, grace_done;
    uint8_t  odo[3], v2u_pad2;
    uint32_t t_2d0;              /* Mk3.5 ABS 0x2D0 (AccBrkActv) last-seen timestamp */
    /* ---- V2X: 0x430 AccEnbl_B_RqDrv edge generator ---- */
    uint32_t t_sel;              /* start of the "send the opposite level" window */
    uint8_t  sel_armed;          /* 1 = window over, b4.3 follows the driver's Adaptive/Normal choice */
    uint8_t  sel_want, sel_pad[2];
    /* ---- V3B: lane display in 0x0A5 / 0x1B5, LKA + LCA switch master, hands-on request ---- */
    uint32_t t_ign_on;           /* start of ignition RUN (or 0x0C8 back after a gap) */
    uint32_t t_line_seq;         /* last time the EyeQ road message counter moved (0 = never) */
    uint32_t t_lca_exit;         /* last time 0x0A5 left mode 6 (0 = never) */
    uint8_t  lca_user_on;        /* LCA switch (IPC request level 0x0C8 b4.3), echoed on 0x1B5 b4.4 */
    uint8_t  sw_cnt_lka, sw_cnt_lca;   /* consecutive 0x0C8 frames that ask for the other level */
    uint8_t  line_seq;           /* EyeQ road message counter at the previous 0x0A5 tick */
    uint8_t  vis, vis_raw;       /* lines usable for lane keeping, b0 left, b1 right: debounced / this tick */
    uint8_t  vis_cnt[2];         /* debounce counters (0x0A5 ticks) */
    uint8_t  spd_gate;           /* lane display speed gate with hysteresis */
    uint8_t  ldw_out, lka_out;   /* LdwActvStats / LkaActvStats of the last 0x0A5 that was really sent */
    uint8_t  echo_sent;          /* a 0x1B5 echo went out since the last ignition RUN start */
    uint32_t t_echo;             /* when that first echo was sent: start of the T_SW_MASTER window */
    uint8_t  sw_master;          /* b0 LKA, b1 LCA: the shim's state stands until the IPC level agrees with it */
    uint8_t  sw_wait;            /* ignition start: the first speed frame has not decided yet between standstill and on the road */
    uint8_t  echo_init;      /* 1 = standstill ignition start, 0x1B5 still sends the stock start frame (T_ECHO_INIT) */
    uint8_t  v3b_pad[1];
    uint32_t t_sw_chg[2];    /* [0] LKA, [1] LCA: when the switch state last changed (ON is not followed for T_SW_ECHO_MIN after it) */
} gate_state_t;

#endif

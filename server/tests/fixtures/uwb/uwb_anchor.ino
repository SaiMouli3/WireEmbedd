// UWB anchor: answers the tag's polls with its receive and transmit timestamps (Qorvo DW3000 API, after its example
// ex_06b_ss_twr_responder). The same board as the tag: XIAO ESP32-S3 + DWM3000; only the firmware differs.
#include <Arduino.h>
#include "dw3000.h"

#define PIN_RST D0
#define PIN_CS D1
#define PIN_IRQ D3
#define PIN_LED RX

static dwt_config_t config = {
    5, DWT_PLEN_128, DWT_PAC8, 9, 9, 1, DWT_BR_6M8, DWT_PHRMODE_STD, DWT_PHRRATE_STD, (129 + 8 - 8), DWT_STS_MODE_OFF, DWT_STS_LEN_64, DWT_PDOA_M0};
extern dwt_txconfig_t txconfig_options;

#define TX_ANT_DLY 16385
#define RX_ANT_DLY 16385
#define POLL_RX_TO_RESP_TX_DLY_UUS 450  // how long the anchor takes to turn around: the reply goes out at this delay

static uint8_t rx_poll_msg[] = {0x41, 0x88, 0, 0xCA, 0xDE, 'W', 'A', 'V', 'E', 0xE0, 0, 0};
static uint8_t tx_resp_msg[] = {0x41, 0x88, 0, 0xCA, 0xDE, 'V', 'E', 'W', 'A', 0xE1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
#define ALL_MSG_COMMON_LEN 10
#define ALL_MSG_SN_IDX 2
#define RESP_MSG_POLL_RX_TS_IDX 10
#define RESP_MSG_RESP_TX_TS_IDX 14
static uint8_t rx_buffer[20];

static bool startUwb() {
  spiBegin(PIN_IRQ, PIN_RST);
  spiSelect(PIN_CS);
  delay(2);
  if (!dwt_checkidlerc()) return false;
  if (dwt_initialise(DWT_DW_INIT) == DWT_ERROR) return false;
  if (dwt_configure(&config)) return false;
  dwt_configuretxrf(&txconfig_options);
  dwt_setrxantennadelay(RX_ANT_DLY);
  dwt_settxantennadelay(TX_ANT_DLY);
  dwt_setlnapamode(DWT_LNA_ENABLE | DWT_PA_ENABLE);
  return true;
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_LED, OUTPUT);
  while (!startUwb()) {
    digitalWrite(PIN_LED, !digitalRead(PIN_LED));
    Serial.println("DWM3000 not ready, retrying");
    delay(500);
  }
}

void loop() {
  uint32_t status;
  dwt_rxenable(DWT_START_RX_IMMEDIATE);
  while (!((status = dwt_read32bitreg(SYS_STATUS_ID)) & (SYS_STATUS_RXFCG_BIT_MASK | SYS_STATUS_ALL_RX_ERR))) {
  }
  if (!(status & SYS_STATUS_RXFCG_BIT_MASK)) {
    dwt_write32bitreg(SYS_STATUS_ID, SYS_STATUS_ALL_RX_ERR);
    return;
  }
  dwt_write32bitreg(SYS_STATUS_ID, SYS_STATUS_RXFCG_BIT_MASK);
  uint32_t frame_len = dwt_read32bitreg(RX_FINFO_ID) & RXFLEN_MASK;
  if (frame_len > sizeof(rx_buffer)) return;
  dwt_readrxdata(rx_buffer, frame_len, 0);
  uint8_t seq = rx_buffer[ALL_MSG_SN_IDX];
  rx_buffer[ALL_MSG_SN_IDX] = 0;
  if (memcmp(rx_buffer, rx_poll_msg, ALL_MSG_COMMON_LEN) != 0) return;
  uint64_t poll_rx_ts = get_rx_timestamp_u64();
  uint32_t resp_tx_time = (poll_rx_ts + (POLL_RX_TO_RESP_TX_DLY_UUS * UUS_TO_DWT_TIME)) >> 8;
  dwt_setdelayedtrxtime(resp_tx_time);
  uint64_t resp_tx_ts = (((uint64_t)(resp_tx_time & 0xFFFFFFFEUL)) << 8) + TX_ANT_DLY;
  resp_msg_set_ts(&tx_resp_msg[RESP_MSG_POLL_RX_TS_IDX], poll_rx_ts);
  resp_msg_set_ts(&tx_resp_msg[RESP_MSG_RESP_TX_TS_IDX], resp_tx_ts);
  tx_resp_msg[ALL_MSG_SN_IDX] = seq;  // the tag matches its poll by this number
  dwt_writetxdata(sizeof(tx_resp_msg), tx_resp_msg, 0);
  dwt_writetxfctrl(sizeof(tx_resp_msg), 0, 1);
  if (dwt_starttx(DWT_START_TX_DELAYED) == DWT_SUCCESS) {
    while (!(dwt_read32bitreg(SYS_STATUS_ID) & SYS_STATUS_TXFRS_BIT_MASK)) {
    }
    dwt_write32bitreg(SYS_STATUS_ID, SYS_STATUS_TXFRS_BIT_MASK);
    digitalWrite(PIN_LED, !digitalRead(PIN_LED));
  }
}

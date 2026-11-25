// UWB tag: measures its distance to the anchor by single-sided two-way ranging (Qorvo DW3000 API, after its example
// ex_06a_ss_twr_initiator) and tells a phone over Bluetooth LE. Board: XIAO ESP32-S3 + DWM3000 (U2) on SPI.
// Wiring: SCK/MISO/MOSI -> SPICLK/SPIMISO/SPIMOSI, D1 -> SPICSn, D0 -> RSTn, D3 -> IRQ (100k to GND), RX -> LED.
#include <Arduino.h>
#include "dw3000.h"
#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLE2902.h>

#define PIN_RST D0
#define PIN_CS D1
#define PIN_IRQ D3
#define PIN_LED RX

// one frame configuration for tag and anchor: channel 5, 128-symbol preamble, 6.8 Mb/s
static dwt_config_t config = {
    5, DWT_PLEN_128, DWT_PAC8, 9, 9, 1, DWT_BR_6M8, DWT_PHRMODE_STD, DWT_PHRRATE_STD, (129 + 8 - 8), DWT_STS_MODE_OFF, DWT_STS_LEN_64, DWT_PDOA_M0};
extern dwt_txconfig_t txconfig_options;

// antenna delays: calibrate once at a known 1 m (Qorvo DWM3000 data sheet 2.3) and write the result here
#define TX_ANT_DLY 16385
#define RX_ANT_DLY 16385
#define POLL_TX_TO_RESP_RX_DLY_UUS 240
#define RESP_RX_TIMEOUT_UUS 400
#define RANGE_EVERY_MS 200
#define AVERAGE_OF 5

static uint8_t tx_poll_msg[] = {0x41, 0x88, 0, 0xCA, 0xDE, 'W', 'A', 'V', 'E', 0xE0, 0, 0};
static uint8_t rx_resp_msg[] = {0x41, 0x88, 0, 0xCA, 0xDE, 'V', 'E', 'W', 'A', 0xE1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
#define ALL_MSG_COMMON_LEN 10
#define ALL_MSG_SN_IDX 2
#define RESP_MSG_POLL_RX_TS_IDX 10
#define RESP_MSG_RESP_TX_TS_IDX 14
static uint8_t frame_seq_nb = 0;
static uint8_t rx_buffer[20];

// Bluetooth: one service, one characteristic the phone reads or subscribes to: the distance in centimetres, as text
#define SERVICE_UUID "6e400001-b5a3-f393-e0a9-e50e24dcca9e"
#define DISTANCE_UUID "6e400003-b5a3-f393-e0a9-e50e24dcca9e"
static BLECharacteristic *distanceChar = nullptr;
static bool phoneConnected = false;

class PhoneLink : public BLEServerCallbacks {
  void onConnect(BLEServer *server) override { phoneConnected = true; }
  void onDisconnect(BLEServer *server) override {
    phoneConnected = false;
    BLEDevice::startAdvertising();  // so the phone can come back
  }
};

static void startBluetooth() {
  BLEDevice::init("UWB Tag");
  BLEServer *server = BLEDevice::createServer();
  server->setCallbacks(new PhoneLink());
  BLEService *service = server->createService(SERVICE_UUID);
  distanceChar = service->createCharacteristic(DISTANCE_UUID, BLECharacteristic::PROPERTY_READ | BLECharacteristic::PROPERTY_NOTIFY);
  distanceChar->addDescriptor(new BLE2902());
  distanceChar->setValue("--");
  service->start();
  BLEAdvertising *adv = BLEDevice::getAdvertising();
  adv->addServiceUUID(SERVICE_UUID);
  adv->setScanResponse(true);
  BLEDevice::startAdvertising();
}

static bool startUwb() {
  spiBegin(PIN_IRQ, PIN_RST);
  spiSelect(PIN_CS);
  delay(2);  // INIT_RC to IDLE_RC
  if (!dwt_checkidlerc()) return false;
  if (dwt_initialise(DWT_DW_INIT) == DWT_ERROR) return false;
  if (dwt_configure(&config)) return false;  // PLL or RX calibration failed
  dwt_configuretxrf(&txconfig_options);
  dwt_setrxantennadelay(RX_ANT_DLY);
  dwt_settxantennadelay(TX_ANT_DLY);
  dwt_setrxaftertxdelay(POLL_TX_TO_RESP_RX_DLY_UUS);
  dwt_setrxtimeout(RESP_RX_TIMEOUT_UUS);
  dwt_setlnapamode(DWT_LNA_ENABLE | DWT_PA_ENABLE);
  return true;
}

// One exchange: poll, wait for the anchor's response, the distance in metres; a negative value when nothing usable came back.
static double rangeOnce() {
  uint32_t status;
  tx_poll_msg[ALL_MSG_SN_IDX] = frame_seq_nb;
  dwt_write32bitreg(SYS_STATUS_ID, SYS_STATUS_TXFRS_BIT_MASK);
  dwt_writetxdata(sizeof(tx_poll_msg), tx_poll_msg, 0);
  dwt_writetxfctrl(sizeof(tx_poll_msg), 0, 1);
  dwt_starttx(DWT_START_TX_IMMEDIATE | DWT_RESPONSE_EXPECTED);
  while (!((status = dwt_read32bitreg(SYS_STATUS_ID)) & (SYS_STATUS_RXFCG_BIT_MASK | SYS_STATUS_ALL_RX_TO | SYS_STATUS_ALL_RX_ERR))) {
  }
  uint8_t sent = frame_seq_nb++;
  if (!(status & SYS_STATUS_RXFCG_BIT_MASK)) {
    dwt_write32bitreg(SYS_STATUS_ID, SYS_STATUS_ALL_RX_TO | SYS_STATUS_ALL_RX_ERR);
    return -1.0;
  }
  dwt_write32bitreg(SYS_STATUS_ID, SYS_STATUS_RXFCG_BIT_MASK);
  uint32_t frame_len = dwt_read32bitreg(RX_FINFO_ID) & RXFLEN_MASK;
  if (frame_len > sizeof(rx_buffer)) return -1.0;
  dwt_readrxdata(rx_buffer, frame_len, 0);
  if (rx_buffer[ALL_MSG_SN_IDX] != sent) return -1.0;  // a late reply to an earlier poll
  rx_buffer[ALL_MSG_SN_IDX] = 0;
  if (memcmp(rx_buffer, rx_resp_msg, ALL_MSG_COMMON_LEN) != 0) return -1.0;
  uint32_t poll_tx_ts = dwt_readtxtimestamplo32();
  uint32_t resp_rx_ts = dwt_readrxtimestamplo32();
  float clockOffsetRatio = ((float)dwt_readclockoffset()) / (uint32_t)(1 << 26);
  uint32_t poll_rx_ts, resp_tx_ts;
  resp_msg_get_ts(&rx_buffer[RESP_MSG_POLL_RX_TS_IDX], &poll_rx_ts);
  resp_msg_get_ts(&rx_buffer[RESP_MSG_RESP_TX_TS_IDX], &resp_tx_ts);
  int32_t rtd_init = resp_rx_ts - poll_tx_ts;
  int32_t rtd_resp = resp_tx_ts - poll_rx_ts;
  double tof = ((rtd_init - rtd_resp * (1 - clockOffsetRatio)) / 2.0) * DWT_TIME_UNITS;
  return tof * SPEED_OF_LIGHT;
}

void setup() {
  Serial.begin(115200);
  pinMode(PIN_LED, OUTPUT);
  startBluetooth();
  while (!startUwb()) {  // the module did not answer: blink and retry rather than range garbage
    digitalWrite(PIN_LED, !digitalRead(PIN_LED));
    Serial.println("DWM3000 not ready, retrying");
    delay(500);
  }
}

void loop() {
  double sum = 0;
  int good = 0;
  for (int i = 0; i < AVERAGE_OF; i++) {
    double d = rangeOnce();
    if (d >= 0 && d < 200.0) {
      sum += d;
      good++;
    }
    delay(5);
  }
  if (good > 0) {
    int cm = (int)(sum / good * 100.0 + 0.5);
    Serial.printf("distance %d cm (%d/%d replies)\n", cm, good, AVERAGE_OF);
    digitalWrite(PIN_LED, HIGH);
    if (distanceChar) {
      distanceChar->setValue(String(cm));
      if (phoneConnected) distanceChar->notify();
    }
  } else {
    Serial.println("no reply from the anchor");
    digitalWrite(PIN_LED, LOW);
    if (distanceChar) distanceChar->setValue("--");
  }
  delay(RANGE_EVERY_MS);
}

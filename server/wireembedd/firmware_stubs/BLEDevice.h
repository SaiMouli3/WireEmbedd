// arduino-esp32 3.3 BLE library (libraries/BLE/src, the Bluedroid stack the ESP32-S3 and C3 builds use): the application-
// facing declarations of BLEDevice, BLEServer, BLEService, BLECharacteristic, BLEDescriptor, BLE2902, BLEUUID, BLEAddress,
// BLEAdvertising and BLEUtils, with their real signatures (read from tag 3.3.13). Values are String, not std::string, since
// 3.0. BLEServer.h, BLEUtils.h, BLE2902.h ... include this file. No implementation: the compile check never links.
#pragma once
#if !defined(ARDUINO_ARCH_ESP32)
#error "BLEDevice.h is arduino-esp32's BLE library: this board's core has no such library (the Pico W uses BTstack instead)"
#endif
#include <stdint.h>
#include <stddef.h>
#include <map>
#include "Arduino.h"

typedef int esp_err_t;
typedef uint8_t esp_bd_addr_t[6];
typedef uint8_t esp_gatt_char_prop_t;
typedef uint8_t esp_gatt_if_t;
typedef union { uint8_t _opaque[64]; } esp_ble_gatts_cb_param_t;
typedef union { uint8_t _opaque[64]; } esp_ble_gap_cb_param_t;
typedef union { uint8_t _opaque[64]; } esp_ble_gattc_cb_param_t;
typedef struct { uint16_t len; union { uint16_t uuid16; uint32_t uuid32; uint8_t uuid128[16]; } uuid; } esp_bt_uuid_t;
typedef struct { esp_bt_uuid_t uuid; uint8_t inst_id; } esp_gatt_id_t;
typedef int esp_gatts_cb_event_t;
typedef int esp_gattc_cb_event_t;
typedef int esp_gap_ble_cb_event_t;
typedef enum { ESP_BT_STATUS_SUCCESS = 0, ESP_BT_STATUS_FAIL } esp_bt_status_t;
typedef enum { BLE_ADDR_TYPE_PUBLIC = 0, BLE_ADDR_TYPE_RANDOM, BLE_ADDR_TYPE_RPA_PUBLIC, BLE_ADDR_TYPE_RPA_RANDOM } esp_ble_addr_type_t;
typedef enum { ADV_CHNL_37 = 1, ADV_CHNL_38 = 2, ADV_CHNL_39 = 4, ADV_CHNL_ALL = 7 } esp_ble_adv_channel_t;
// ESP32-S3 / C3 TX power steps (esp_bt.h); N12..P9 are the names older sketches use
typedef enum {
  ESP_PWR_LVL_N24 = 0, ESP_PWR_LVL_N21, ESP_PWR_LVL_N18, ESP_PWR_LVL_N15, ESP_PWR_LVL_N12, ESP_PWR_LVL_N9, ESP_PWR_LVL_N6, ESP_PWR_LVL_N3,
  ESP_PWR_LVL_N0, ESP_PWR_LVL_P3, ESP_PWR_LVL_P6, ESP_PWR_LVL_P9, ESP_PWR_LVL_P12, ESP_PWR_LVL_P15, ESP_PWR_LVL_P18, ESP_PWR_LVL_P20,
  ESP_PWR_LVL_INVALID = 0xFF
} esp_power_level_t;
typedef enum {
  ESP_BLE_PWR_TYPE_CONN_HDL0 = 0, ESP_BLE_PWR_TYPE_CONN_HDL1, ESP_BLE_PWR_TYPE_CONN_HDL2, ESP_BLE_PWR_TYPE_CONN_HDL3, ESP_BLE_PWR_TYPE_CONN_HDL4,
  ESP_BLE_PWR_TYPE_CONN_HDL5, ESP_BLE_PWR_TYPE_CONN_HDL6, ESP_BLE_PWR_TYPE_CONN_HDL7, ESP_BLE_PWR_TYPE_CONN_HDL8, ESP_BLE_PWR_TYPE_ADV,
  ESP_BLE_PWR_TYPE_SCAN, ESP_BLE_PWR_TYPE_DEFAULT, ESP_BLE_PWR_TYPE_NUM
} esp_ble_power_type_t;
#define ESP_GATT_PERM_READ (1 << 0)
#define ESP_GATT_PERM_READ_ENCRYPTED (1 << 1)
#define ESP_GATT_PERM_READ_ENC_MITM (1 << 2)
#define ESP_GATT_PERM_WRITE (1 << 4)
#define ESP_GATT_PERM_WRITE_ENCRYPTED (1 << 5)
#define ESP_GATT_PERM_WRITE_ENC_MITM (1 << 6)
#define ESP_UUID_LEN_16 2
#define ESP_UUID_LEN_32 4
#define ESP_UUID_LEN_128 16

typedef struct {
  void *peer_device;
  bool connected;
  uint16_t mtu;
} conn_status_t;

class BLEServer;
class BLEService;
class BLECharacteristic;
class BLEDescriptor;
class BLEAdvertising;
class BLEClient;
class BLEScan;

class BLEAddress {
public:
  BLEAddress();
  BLEAddress(esp_bd_addr_t address, uint8_t type = 0);
  BLEAddress(const String &stringAddress, uint8_t type = 0);
  bool equals(const BLEAddress &otherAddress) const;
  bool operator==(const BLEAddress &otherAddress) const;
  bool operator!=(const BLEAddress &otherAddress) const;
  bool operator<(const BLEAddress &otherAddress) const;
  uint8_t *getNative();
  uint8_t getType() const;
  void setType(uint8_t type);
  String toString() const;
};

class BLEUUID {
public:
  BLEUUID(String uuid);
  BLEUUID(uint16_t uuid);
  BLEUUID(uint32_t uuid);
  BLEUUID(uint8_t *pData, size_t size, bool msbFirst);
  BLEUUID(uint32_t first, uint16_t second, uint16_t third, uint64_t fourth);
  BLEUUID();
  BLEUUID(esp_bt_uuid_t uuid);
  BLEUUID(esp_gatt_id_t gattId);
  uint8_t bitSize();
  bool equals(const BLEUUID &uuid) const;
  BLEUUID to128();
  BLEUUID to16();
  String toString() const;
  static BLEUUID fromString(String uuid);
  bool operator==(const BLEUUID &rhs) const;
  bool operator!=(const BLEUUID &rhs) const;
  esp_bt_uuid_t *getNative();
};

class BLEDescriptorCallbacks;
class BLEDescriptor {
public:
  BLEDescriptor(const char *uuid, uint16_t max_len = 100);
  BLEDescriptor(BLEUUID uuid, uint16_t max_len = 100);
  virtual ~BLEDescriptor();
  uint16_t getHandle() const;
  size_t getLength() const;
  BLEUUID getUUID() const;
  uint8_t *getValue() const;
  BLECharacteristic *getCharacteristic() const;
  void setAccessPermissions(uint16_t perm);
  void setCallbacks(BLEDescriptorCallbacks *pCallbacks);
  void setValue(const uint8_t *data, size_t size);
  void setValue(const String &value);
  String toString() const;
};
class BLEDescriptorCallbacks {
public:
  virtual ~BLEDescriptorCallbacks();
  virtual void onRead(BLEDescriptor *pDescriptor);
  virtual void onWrite(BLEDescriptor *pDescriptor);
};

class BLE2902 : public BLEDescriptor {
public:
  BLE2902();
  bool getNotifications();
  bool getIndications();
  void setNotifications(bool flag);
  void setIndications(bool flag);
};

// 0x2901 Characteristic User Description (3.x)
class BLE2901 : public BLEDescriptor {
public:
  BLE2901();
  void setDescription(const String &desc);
};

class BLECharacteristicCallbacks;
class BLECharacteristic {
public:
  static const uint32_t indicationTimeout = 1000;
  static const uint32_t PROPERTY_READ = 1 << 0;
  static const uint32_t PROPERTY_READ_ENC = 0;
  static const uint32_t PROPERTY_READ_AUTHEN = 0;
  static const uint32_t PROPERTY_READ_AUTHOR = 0;
  static const uint32_t PROPERTY_WRITE = 1 << 1;
  static const uint32_t PROPERTY_WRITE_NR = 1 << 5;
  static const uint32_t PROPERTY_WRITE_ENC = 0;
  static const uint32_t PROPERTY_WRITE_AUTHEN = 0;
  static const uint32_t PROPERTY_WRITE_AUTHOR = 0;
  static const uint32_t PROPERTY_NOTIFY = 1 << 2;
  static const uint32_t PROPERTY_BROADCAST = 1 << 3;
  static const uint32_t PROPERTY_INDICATE = 1 << 4;
  BLECharacteristic(const char *uuid, uint32_t properties = 0);
  BLECharacteristic(BLEUUID uuid, uint32_t properties = 0);
  virtual ~BLECharacteristic();
  void addDescriptor(BLEDescriptor *pDescriptor);
  BLEDescriptor *getDescriptorByUUID(const char *descriptorUUID) const;
  BLEDescriptor *getDescriptorByUUID(BLEUUID descriptorUUID) const;
  BLEUUID getUUID() const;
  String getValue() const;
  uint8_t *getData();
  size_t getLength() const;
  void indicate();
  void notify(bool is_notification = true);
  void setCallbacks(BLECharacteristicCallbacks *pCallbacks);
  void setValue(const uint8_t *data, size_t size);
  void setValue(const String &value);
  void setValue(uint16_t data16);
  void setValue(uint32_t data32);
  void setValue(int data32);
  void setValue(float data32);
  void setValue(double data64);
  String toString() const;
  uint16_t getHandle() const;
  void setAccessPermissions(uint16_t perm);
  esp_gatt_char_prop_t getProperties() const;
  void setReadProperty(bool value);
  void setWriteProperty(bool value);
  void setNotifyProperty(bool value);
  void setBroadcastProperty(bool value);
  void setIndicateProperty(bool value);
  void setWriteNoResponseProperty(bool value);
};
class BLECharacteristicCallbacks {
public:
  typedef enum {
    SUCCESS_INDICATE, SUCCESS_NOTIFY, ERROR_INDICATE_DISABLED, ERROR_NOTIFY_DISABLED, ERROR_GATT, ERROR_NO_CLIENT, ERROR_NO_SUBSCRIBER,
    ERROR_INDICATE_TIMEOUT, ERROR_INDICATE_FAILURE
  } Status;
  virtual ~BLECharacteristicCallbacks();
  virtual void onRead(BLECharacteristic *pCharacteristic);
  virtual void onWrite(BLECharacteristic *pCharacteristic);
  virtual void onNotify(BLECharacteristic *pCharacteristic);
  virtual void onStatus(BLECharacteristic *pCharacteristic, Status s, uint32_t code);
  virtual void onRead(BLECharacteristic *pCharacteristic, esp_ble_gatts_cb_param_t *param);
  virtual void onWrite(BLECharacteristic *pCharacteristic, esp_ble_gatts_cb_param_t *param);
};

class BLEService {
public:
  void addCharacteristic(BLECharacteristic *pCharacteristic);
  BLECharacteristic *createCharacteristic(const char *uuid, uint32_t properties);
  BLECharacteristic *createCharacteristic(BLEUUID uuid, uint32_t properties);
  void dump();
  BLECharacteristic *getCharacteristic(const char *uuid);
  BLECharacteristic *getCharacteristic(BLEUUID uuid);
  BLEUUID getUUID();
  BLEServer *getServer();
  bool start();
  void stop();
  String toString();
  uint16_t getHandle();
};

class BLEServerCallbacks;
class BLEServer {
public:
  uint32_t getConnectedCount();
  BLEService *createService(const char *uuid);
  BLEService *createService(BLEUUID uuid, uint32_t numHandles = 15, uint8_t inst_id = 0);
  BLEAdvertising *getAdvertising();
  void setCallbacks(BLEServerCallbacks *pCallbacks);
  void startAdvertising();
  void removeService(BLEService *service);
  BLEService *getServiceByUUID(const char *uuid);
  BLEService *getServiceByUUID(BLEUUID uuid);
  void start();
  bool isStarted();
  void advertiseOnDisconnect(bool enable);
  std::map<uint16_t, conn_status_t> getPeerDevices(bool client);
  uint16_t getPeerMTU(uint16_t conn_id);
  uint16_t getConnId();
  bool connect(BLEAddress address);
  bool requestConnParams(esp_bd_addr_t remote_bda, uint16_t minInterval, uint16_t maxInterval, uint16_t latency, uint16_t timeout);
  void disconnect(uint16_t connId);
};
class BLEServerCallbacks {
public:
  virtual ~BLEServerCallbacks() {}
  virtual void onConnect(BLEServer *pServer);
  virtual void onDisconnect(BLEServer *pServer);
  virtual void onConnect(BLEServer *pServer, esp_ble_gatts_cb_param_t *param);
  virtual void onDisconnect(BLEServer *pServer, esp_ble_gatts_cb_param_t *param);
  virtual void onMtuChanged(BLEServer *pServer, esp_ble_gatts_cb_param_t *param);
  virtual void onConnParamsUpdate(esp_bd_addr_t remote_bda, uint16_t interval, uint16_t latency, uint16_t timeout, esp_bt_status_t status);
};

class BLEAdvertisementData {
public:
  void setAppearance(uint16_t appearance);
  void setCompleteServices(BLEUUID uuid);
  void setFlags(uint8_t);
  void setManufacturerData(String data);
  void setName(String name);
  void setPartialServices(BLEUUID uuid);
  void setServiceData(BLEUUID uuid, String data);
  void setShortName(String name);
  void setPreferredParams(uint16_t min, uint16_t max);
  void addTxPower();
  void addData(String data);
  void addData(char *data, size_t length);
  String getPayload();
};
class BLEAdvertising {
public:
  BLEAdvertising();
  void addServiceUUID(BLEUUID serviceUUID);
  void addServiceUUID(const char *serviceUUID);
  bool removeServiceUUID(int index);
  bool removeServiceUUID(BLEUUID serviceUUID);
  bool removeServiceUUID(const char *serviceUUID);
  bool stop();
  void reset();
  void setAppearance(uint16_t appearance);
  void setAdvertisementType(uint8_t adv_type);
  void setMaxInterval(uint16_t maxinterval);
  void setMinInterval(uint16_t mininterval);
  bool setAdvertisementData(BLEAdvertisementData &advertisementData);
  void setScanFilter(bool scanRequestWhitelistOnly, bool connectWhitelistOnly);
  bool setScanResponseData(BLEAdvertisementData &advertisementData);
  void setMinPreferred(uint16_t);
  void setMaxPreferred(uint16_t);
  void setScanResponse(bool);
  void setPrivateAddress(esp_ble_addr_type_t type = BLE_ADDR_TYPE_RANDOM);
  bool setDeviceAddress(esp_bd_addr_t addr, esp_ble_addr_type_t type = BLE_ADDR_TYPE_RANDOM);
  void setAdvertisementChannelMap(esp_ble_adv_channel_t channel_map);
  bool start();
};

class BLEDevice {
public:
  static BLEClient *createClient();
  static BLEServer *createServer();
  static BLEAddress getAddress();
  static BLEServer *getServer();
  static BLEScan *getScan();
  static String getValue(BLEAddress bdAddress, BLEUUID serviceUUID, BLEUUID characteristicUUID);
  static bool init(String deviceName = "");
  static void setPower(esp_power_level_t powerLevel, esp_ble_power_type_t powerType = ESP_BLE_PWR_TYPE_DEFAULT);
  static int getPower(esp_ble_power_type_t powerType = ESP_BLE_PWR_TYPE_DEFAULT);
  static void setValue(BLEAddress bdAddress, BLEUUID serviceUUID, BLEUUID characteristicUUID, String value);
  static String toString();
  static esp_err_t setMTU(uint16_t mtu);
  static uint16_t getMTU();
  static bool getInitialized();
  static BLEAdvertising *getAdvertising();
  static void startAdvertising();
  static void stopAdvertising();
  static std::map<uint16_t, conn_status_t> getPeerDevices(bool client);
  static void deinit(bool release_memory = false);
  static String getDeviceName();
};

class BLEUtils {
public:
  static char *buildHexData(uint8_t *target, const uint8_t *source, uint8_t length);
  static String buildPrintData(uint8_t *source, size_t length);
  static String characteristicPropertiesToString(uint8_t prop);
  static String gattCharacteristicUUIDToString(uint32_t characteristicUUID);
  static String gattDescriptorUUIDToString(uint32_t descriptorUUID);
  static String gattServiceToString(uint32_t serviceId);
};

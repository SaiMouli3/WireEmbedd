// dw3000_mac_802_15_4.h of the same library (802.15.4 MAC header helpers for its AES examples): interface stub.
#pragma once
#include "dw3000.h"
#define NUM_OF_KEY_OPTIONS 3
#define EXTENDED_ADDR 8
#define AUX_SECURITY_LEVEL_SHIFT_VALUE 0
#define AUX_KEY_IDENTIFIER_MODE_SHIFT_VALUE 3
#define AUX_FRAME_CNT_SUPPRESSION_SHIFT_VALUE 5
#define AUX_ASN_IN_NONCE 6
#define AUX_FRAME_CNT_SIZE 4
#define DATA_FRAME_VERSION 2
#define MAC_FRAME_TYPE_SHIFT_VALUE 0
#define MAC_FRAME_SECURITY_ENABLED_SHIFT_VALUE 3
#define MAC_FRAME_FRAME_PENDING_SHIFT_VALUE 4
#define MAC_FRAME_AR_SHIFT_VALUE 5
#define MAC_FRAME_PAN_ID_SHIFT_VALUE 6
#define MAC_FRAME_SEQ_NUM_SUPPRESS_SHIFT_VALUE 0
#define MAC_FRAME_IE_PRESET_SHIFT_VALUE 1
#define MAC_FRAME_DEST_ADDR_MODE_SHIFT_VALUE 2
#define MAC_FRAME_FRAME_VER_SHIFT_VALUE 4
#define MAC_FRAME_SRC_ADDR_MODE_SHIFT_VALUE 6
#define SECURITY_ENABLE_BIT_MASK 0x8
#define MAC_FRAME_HEADER_SIZE(mac_frame_ptr) sizeof((mac_frame_ptr)->mhr_802_15_4)
#define MHR_802_15_4_PTR(mac_frame_ptr) &((mac_frame_ptr)->mhr_802_15_4)
#define PAYLOAD_PTR_802_15_4(mac_frame_ptr) (mac_frame_ptr)->payload_ptr
#define MAC_FRAME_FRAME_CTRL_802_15_4(mac_frame_ptr,index) (mac_frame_ptr)->mhr_802_15_4.frame_ctrl[index]
#define MAC_FRAME_SEQ_NUM_802_15_4(mac_frame_ptr) (mac_frame_ptr)->mhr_802_15_4.sequence_num
#define MAC_FRAME_DEST_PAN_ID_802_15_4(mac_frame_ptr,index) (mac_frame_ptr)->mhr_802_15_4.dest_pan_id[index]
#define MAC_FRAME_DEST_ADDR_ID_802_15_4(mac_frame_ptr,index) (mac_frame_ptr)->mhr_802_15_4.dest_addr[index]
#define MAC_FRAME_SRC_ADDR_802_15_4(mac_frame_ptr,index) (mac_frame_ptr)->mhr_802_15_4.src_addr[index]
#define MAC_FRAME_SRC_ADDR_PTR_802_15_4(mac_frame_ptr) (mac_frame_ptr)->mhr_802_15_4.src_addr
#define MAC_FRAME_AUX_SECURITY_CTRL_802_15_4(mac_frame_ptr) (mac_frame_ptr)->mhr_802_15_4.aux_security.security_ctrl
#define MAC_FRAME_AUX_FRAME_CNT_802_15_4(mac_frame_ptr,index) (mac_frame_ptr)->mhr_802_15_4.aux_security.frame_counter[index]
#define MAC_FRAME_AUX_FRAME_CNT_PTR_802_15_4(mac_frame_ptr) (mac_frame_ptr)->mhr_802_15_4.aux_security.frame_counter
#define MAC_FRAME_AUX_FRAME_GET_CNT_802_15_4_PTR(mac_frame_ptr) (uint8_t *)(&(mac_frame_ptr)->mhr_802_15_4.aux_security.frame_counter)
#define MAC_FRAME_AUX_KEY_IDENTIFY_802_15_4(mac_frame_ptr) (mac_frame_ptr)->mhr_802_15_4.aux_security.key_indentifier
typedef struct { uint8_t security_ctrl; uint8_t frame_counter[4]; uint8_t key_indentifier; }aux_security_t;
typedef struct { uint8_t frame_ctrl[2]; uint8_t sequence_num; uint8_t dest_pan_id[2]; uint8_t dest_addr[EXTENDED_ADDR]; uint8_t src_addr[EXTENDED_ADDR]; aux_security_t aux_security; }mhr_802_15_4_t;
typedef enum { AUX_SEC_LEVEL_DATA_CONF_OFF_MIC_0=0, AUX_SEC_LEVEL_DATA_CONF_OFF_MIC_4, AUX_SEC_LEVEL_DATA_CONF_OFF_MIC_8, AUX_SEC_LEVEL_DATA_CONF_OFF_MIC_16, AUX_SEC_LEVEL_RESERVED, AUX_SEC_LEVEL_DATA_CONF_ON_MIC_4, AUX_SEC_LEVEL_DATA_CONF_ON_MIC_8, AUX_SEC_LEVEL_DATA_CONF_ON_MIC_16 }aux_security_level_e;
typedef enum { AUX_KEY_IDEN_MODE_ORIGINATOR_RECIPIENT=0, AUX_KEY_IDEN_MODE_KEY_INDEX, AUX_KEY_IDEN_MODE_4_OCTET_KEY_SOUCE_AND_INDEX, AUX_KEY_IDEN_MODE_8_OCTET_KEY_SOUCE_AND_INDEX }aux_key_indentifier_mode_e;
typedef enum { AUX_FRAME_CNT_SUPPRESS_OFF=0, AUX_FRAME_CNT_SUPPRESS_ON }aux_frame_cnt_suppress_e;
typedef enum { AUX_ASN_IN_NOUNCE_FRAME_CNT_GEN_NONCE=0, AUX_ASN_IN_NOUNCE_FRAME_CNT_NOT_GEN_NONCE }aux_asn_in_nonce_e;
typedef enum { MAC_FRAME_TYPE_802_15_4_BEACON=0, MAC_FRAME_TYPE_802_15_4_DATA, MAC_FRAME_TYPE_802_15_4_ACK, MAC_FRAME_TYPE_802_15_4_MAC_CMD, MAC_FRAME_TYPE_802_15_4_RESERVED, MAC_FRAME_TYPE_802_15_4_MULTI, MAC_FRAME_TYPE_802_15_4_FRAGMENT, MAC_FRAME_TYPE_802_15_4_EXTENDED }mac_frame_type_802_15_4_e;
typedef enum { MAC_SEC_EN_UN_PROTECTED=0, MAC_SEC_EN_PROTECTED }mac_security_en_802_15_4_e;
typedef enum { MAC_PEND_FRAME_NO_MORE_DATA=0, MAC_PEND_FRAME_MORE_DATA }mac_pend_frame_802_15_4_e;
typedef enum { MAC_AR_NO_ACK=0, MAC_AR_ACK }mac_AR_802_15_4_e;
typedef enum { MAC_PEND_ID_COMPRESS_DEST_EXIST_SOURCE_NOT=0, MAC_PEND_ID_COMPRESS_NO }mac_pand_id_compress_802_15_4_e;
typedef enum { MAC_SEQ_NUM_SUPP_PRESENT=0, MAC_SEQ_NUM_SUPP_NOT_PRESENT }mac_seq_num_suppress_802_15_4_e;
typedef enum { MAC_IE_PRESENT_NO=0, MAC_IE_PRESENT_YES }mac_ie_present_802_15_4_e;
typedef enum { MAC_DEST_ADDR_MODE_NO_PEND_AND_ADDR=0, MAC_DEST_ADDR_MODE_RESERVED, MAC_DEST_ADDR_MODE_SHORT_ADDR_16_BITS, MAC_DEST_ADDR_MODE_EXT_ADDR_64_BITS }mac_dest_addr_mode_802_15_4_e;
typedef enum { MAC_SRC_ADDR_MODE_NO_PEND_AND_ADDR=0, MAC_SRC_ADDR_MODE_RESERVED, MAC_SRC_ADDR_MODE_SHORT_ADDR_16_BITS, MAC_SRC_ADDR_MODE_EXT_ADDR_64_BITS }mac_src_addr_mode_802_15_4_e;
typedef struct { mhr_802_15_4_t mhr_802_15_4; uint8_t *payload_ptr; }mac_frame_802_15_4_format_t;
typedef enum { SECURITY_STATE_SECURE=0, SECURITY_STATE_NOT_SECURE }security_state_e;
void mac_frame_init_mac_frame_ctrl(mac_frame_802_15_4_format_t *mac_frame_ptr);
void mac_frame_set_pan_ids_and_addresses_802_15_4(mac_frame_802_15_4_format_t *mac_frame_ptr,uint16_t dest_pan_id,uint64_t dest_addr,uint64_t src_addr);
void mac_frame_update_sequence_number(mac_frame_802_15_4_format_t *mac_frame_ptr,uint8_t seq_num);
void mac_frame_update_aux_frame_cnt(mac_frame_802_15_4_format_t *mac_frame_ptr,uint32_t frame_cnt);
void mac_frame_set_aux_key_identifier(mac_frame_802_15_4_format_t *mac_frame_ptr,uint8_t key_index);
uint8_t mac_frame_get_aux_key_identifier(mac_frame_802_15_4_format_t *mac_frame_ptr);
uint32_t mac_frame_get_aux_frame_cnt(mac_frame_802_15_4_format_t *mac_frame_ptr);
void mac_frame_get_nonce(mac_frame_802_15_4_format_t *mac_frame_ptr, uint8_t* aes_iv);
void mac_frame_set_aux_security_control(mac_frame_802_15_4_format_t *mac_frame_ptr);
uint8_t mac_frame_get_aux_mic_size(mac_frame_802_15_4_format_t *mac_frame_ptr);
aes_results_e rx_aes_802_15_4(mac_frame_802_15_4_format_t *mac_frame_ptr,uint16_t frame_length,dwt_aes_job_t *aes_job,uint16_t max_payload, dwt_aes_key_t *aes_key_ptr,uint64_t exp_src_addr,uint64_t exp_dst_addr,dwt_aes_config_t *aes_config);
security_state_e get_security_state(mac_frame_802_15_4_format_t *mac_frame_ptr);
void get_src_and_dst_frame_addr(mac_frame_802_15_4_format_t *mac_frame_ptr,uint64_t *src, uint64_t *dst);

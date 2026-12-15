/*
 * Annita-1 SD replay sender
 * Board: Waveshare ESP32-S3-Touch-LCD-2
 *
 * Replaces the camera: reads JPEG files listed in /list.txt on the SD card
 * and sends them over the same framed UART link the camera sketch uses:
 *
 *   AA 55 | VER | TYPE | SEQ(2) | LEN(2) | HCRC8 | JPEG bytes | CRC16(2)   (protocol v2, see annita_link.h) - FAULT CAMPAIGN VARIANT: damages 1 frame in 5 on purpose, see fault_plan.h
 *
 * The M4 and M7 firmware see no difference. No camera, no display, no touch:
 * the SPI bus (GPIO 38/39/40) is used only by the SD card.
 *
 * SD pins come from the Waveshare 03_sd_card_test demo.
 * LinkSerial pins are the same as camera-firmware.ino (RX=44, TX=43).
 */

#include <SPI.h>
#include <SD.h>
#include <HardwareSerial.h>

// SD (SPI)
#define SD_SCLK_PIN 39
#define SD_MISO_PIN 40
#define SD_MOSI_PIN 38
#define SD_CS_PIN   41

// The LCD shares the SPI bus and is not initialized here. Keep its chip
// select deasserted so it cannot react to SD traffic.
#define LCD_CS_PIN  45

// UART link to the RT1170 (same as the camera sketch)
#define LINK_RX_PIN 44
#define LINK_TX_PIN 43

#define MAX_JPEG_BYTES   8000   // M4 limit (SHM_JPEG_MAX)
#define FRAME_PERIOD_MS  2000   // 115200 baud needs ~0.7 s for 8 kB: do not go below ~1000
#define START_DELAY_MS   10000  // let the M7 boot and release the M4 first
#include "annita_link.h"
#include "fault_plan.h"
static uint16_t link_seq = 0;

#define LIST_PATH        "/list.txt"
#define REPEAT_PASSES    1      // 0 = loop forever

HardwareSerial LinkSerial(1);

static uint32_t frame_no = 0;
static uint32_t skipped = 0;

static bool send_file(const String &path)
{
  File f = SD.open(path.c_str());
  if (!f) {
    Serial.printf("SKIP (open failed): %s\n", path.c_str());
    skipped++;
    return false;
  }
  size_t n = f.size();
  if (n == 0 || n > MAX_JPEG_BYTES) {
    Serial.printf("SKIP (size %u): %s\n", (unsigned)n, path.c_str());
    f.close();
    skipped++;
    return false;
  }
  uint8_t *buf = (uint8_t *)ps_malloc(n);
  if (!buf) buf = (uint8_t *)malloc(n);
  if (!buf) {
    Serial.println("SKIP (no memory)");
    f.close();
    skipped++;
    return false;
  }
  size_t got = f.read(buf, n);
  f.close();
  if (got != n) {
    Serial.printf("SKIP (short read %u/%u): %s\n", (unsigned)got, (unsigned)n, path.c_str());
    free(buf);
    skipped++;
    return false;
  }

  uint8_t *frame = (uint8_t *)ps_malloc(n + LINK_OVERHEAD + PLAN_EXTRA);
  if (!frame) frame = (uint8_t *)malloc(n + LINK_OVERHEAD + PLAN_EXTRA);
  if (!frame) {
    Serial.println("SKIP (no memory for frame)");
    free(buf);
    skipped++;
    return false;
  }
  uint16_t sent_seq = link_seq++;
  size_t fn = link_encode(frame, LINK_TYPE_JPEG, sent_seq, buf, (uint16_t)n);
  uint16_t crc16 = (uint16_t)(frame[fn - 2] | ((uint16_t)frame[fn - 1] << 8));
  int kind = plan_kind(sent_seq);
  size_t fsend = plan_apply(kind, frame, fn);
  LinkSerial.write(frame, fsend);
  LinkSerial.flush();
  free(frame);

  frame_no++;
  Serial.printf("Frame sent: #%u %s %u bytes JPEG, seq %u, crc16 0x%04x, fault %s\n",
                (unsigned)frame_no, path.c_str(), (unsigned)n, (unsigned)sent_seq, (unsigned)crc16, plan_name(kind));
  free(buf);
  return true;
}

void setup()
{
  Serial.begin(115200);
  delay(500);

  pinMode(LCD_CS_PIN, OUTPUT);
  digitalWrite(LCD_CS_PIN, HIGH);

  LinkSerial.begin(115200, SERIAL_8N1, LINK_RX_PIN, LINK_TX_PIN);

  SPI.begin(SD_SCLK_PIN, SD_MISO_PIN, SD_MOSI_PIN, SD_CS_PIN);
  if (!SD.begin(SD_CS_PIN)) {
    Serial.println("SD init FAILED");
    return;
  }
  Serial.printf("SD OK, type %d, %llu MB\n", SD.cardType(), SD.cardSize() / (1024 * 1024));
  Serial.printf("Waiting %d ms before sending\n", START_DELAY_MS);
  delay(START_DELAY_MS);
}

void loop()
{
  static uint32_t pass = 0;

  File list = SD.open(LIST_PATH);
  if (!list) {
    Serial.println("Cannot open " LIST_PATH);
    delay(5000);
    return;
  }

  pass++;
  Serial.printf("--- pass %u ---\n", (unsigned)pass);

  while (list.available()) {
    String name = list.readStringUntil('\n');
    name.trim();
    if (name.length() == 0) continue;
    send_file(name);
    delay(FRAME_PERIOD_MS);
  }
  list.close();

  Serial.printf("LIST DONE pass %u: %u sent, %u skipped\n",
                (unsigned)pass, (unsigned)frame_no, (unsigned)skipped);

  if (REPEAT_PASSES != 0 && pass >= REPEAT_PASSES) {
    Serial.println("FINISHED");
    for (;;) delay(1000);
  }
}

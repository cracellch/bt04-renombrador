#include <SoftwareSerial.h>
// Puente USB <-> modulo BT con pines y velocidad elegibles desde la PC.
// 0x01 <i> = velocidad rates[i]; 0x02 <rx> <tx> = cambia pines (A0=14 ... A5=19);
// 0x03 = responde "PINES:" + 18 digitos 0/1 con el nivel de D2..A5 (para encontrar el TXD).
const long rates[] = {9600, 38400, 57600, 115200, 19200, 4800, 2400, 1200};
long rate = 9600;
int rxPin = 7, txPin = 8;
SoftwareSerial *bt;

void abrir() { bt = new SoftwareSerial(rxPin, txPin); bt->begin(rate); }
void setup() { Serial.begin(115200); abrir(); Serial.println(F("PUENTE_LISTO v2")); }
int rd() { while (!Serial.available()) {} return Serial.read(); }

void loop() {
  if (bt->available()) Serial.write(bt->read());
  if (Serial.available()) {
    int c = Serial.read();
    if (c == 0x01) { int i = rd(); if (i < 8) { rate = rates[i]; bt->end(); bt->begin(rate); } }
    else if (c == 0x02) { rxPin = rd(); txPin = rd(); bt->end(); delete bt; abrir(); }
    else if (c == 0x03) {
      bt->end(); delete bt;
      for (int p = 2; p <= 19; p++) pinMode(p, INPUT);
      delay(5);
      Serial.print(F("PINES:"));
      for (int p = 2; p <= 19; p++) Serial.print(digitalRead(p));
      Serial.println();
      abrir();
    }
    else bt->write(c);
  }
}

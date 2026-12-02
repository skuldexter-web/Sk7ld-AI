# SKILL: RF & SDR (RTL-SDR)

## Trigger
rf, sdr, rtl-sdr, rtlsdr, software defined radio, radio, sub-ghz, 433mhz, 868mhz, ism band, rtl_433, gqrx, gnuradio, signal, demodulate, spectrum, ads-b, pager, remote, key fob, sub-1ghz

## Summary
Receive, identify and analyse radio signals with an RTL-SDR (receive-only) on authorised, legal frequencies.

## Methodology
Setup:
- Plug in the RTL-SDR; confirm it enumerates (rtl_test). SK7LD-AI's hardware scan lists SDR dongles.
- Know your local law: receiving is often legal; decoding some services and any transmitting usually is not. Stay legal and in scope.

Survey the spectrum:
- Visualise with gqrx / SDR++ / CubicSDR; sweep common ISM bands (433.92 MHz, 868 MHz, 915 MHz region-dependent).
- Watch for bursts from sensors, remotes, weather stations, TPMS, pagers.

Identify + decode (receive-only):
- rtl_433 auto-decodes many ISM-band devices (weather sensors, TPMS, door sensors, energy meters).
- ADS-B aircraft (1090 MHz): dump1090.
- Capture raw IQ for offline analysis in GNU Radio / Universal Radio Hacker (URH) to find modulation (OOK/ASK/FSK), bit timing and framing.

Analyse:
- In URH: demodulate, find the preamble/sync, extract the bitstream, diff captures to spot rolling vs fixed codes.
- Document frequency, modulation, symbol rate, encoding.

Rules:
- Receive-only unless you own the device and transmitting is legal where you are. Never interfere with licensed or safety services. Replay/transmit tests need your own hardware and explicit authorisation.

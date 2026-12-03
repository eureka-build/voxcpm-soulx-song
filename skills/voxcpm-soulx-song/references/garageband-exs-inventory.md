# GarageBand / Logic EXS Offline Instrument Inventory

Probed automatically on `2026-12-02 22:18` using `/Volumes/SSD/VoxCPM-SoulX-Song/bin/gb_render --probe`.

> **100% Native GarageBand Upgrade (`scripts/gb_caf_sampler.py`)**: Even when `AVAudioUnitSampler` fails with `-10868` / `-43` on consolidated `.caf` patches, `scripts/gb_caf_sampler.py` reads the installed GarageBand / Logic EXS zone maps and `.caf` / `.wav` studio sample banks directly (`afconvert` + polyphase `44.1 -> 48 kHz` resampling) to render **Steinway D-274 Grand Piano** (`Steinway Piano_consolidated.caf`), **SoCal Live Studio Drum Kit** (6 `SoCal Kit *_consolidated.caf` banks with Hi-Hat choke & round-robin), **Studio Acoustic Guitar** (`Acoustic Guitar_consolidated.caf`), and **Rhodes EPiano Mrk II** (`Alchemy Samples/.../EPiano Mrk II/*.wav`) with **0% FluidR3 GM dependency**.

## Summary
- **Total `.exs` files discovered**: `66`
- **`WORKING_AUDIBLE`** (load OK & produce audio): `35`
- **`LOAD_OK_SILENT`** (load OK, silent across probed MIDI notes): `0`
- **`FAILED`** (e.g., `-43` missing sound-library samples / `-10868`): `31`

> Tip: If you open GarageBand → *Sound Library → Download All Available Sounds*, re-run `scripts/probe_exs_inventory.py` to refresh this inventory.

## Acoustic Pianos (2)
| Status | Instrument | Path | BestNote | RMS | Peak | RecGain / Error |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `FAILED` | Steinway Grand Piano 2 | `Logic/Sampler Instruments/01 Acoustic Pianos/Steinway Grand Piano 2.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | Steinway Piano 2 | `Logic/Sampler Instruments/01 Acoustic Pianos/Steinway Piano 2.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |

## Guitars (2)
| Status | Instrument | Path | BestNote | RMS | Peak | RecGain / Error |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `FAILED` | Acoustic Guitar | `Logic/Sampler Instruments/08 Guitars/Acoustic Guitar.exs` | — | — | — | `code=-43` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -43.)) |
| `WORKING_AUDIBLE` | Vintage Strat | `Logic/Sampler Instruments/08 Guitars/Vintage Strat.exs` | `48` | `0.2269` | `1.0966` | `gain ~0.22` |

## Bass (2)
| Status | Instrument | Path | BestNote | RMS | Peak | RecGain / Error |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `WORKING_AUDIBLE` | Upright Jazz Bass | `Logic/Sampler Instruments/02 Bass/01 Acoustic Bass/Upright Jazz Bass.exs` | `36` | `0.3511` | `0.9319` | `gain ~0.14` |
| `WORKING_AUDIBLE` | Fingerstyle Electric Bass | `Logic/Sampler Instruments/02 Bass/02 Electric Bass/Fingerstyle Electric Bass.exs` | `48` | `0.2995` | `1.0853` | `gain ~0.17` |

## Strings (1)
| Status | Instrument | Path | BestNote | RMS | Peak | RecGain / Error |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `WORKING_AUDIBLE` | String Ensemble | `Logic/Sampler Instruments/09 Orchestral/09 Strings/String Ensemble.exs` | `55` | `0.0200` | `0.0741` | `gain ~2.0` |

## Woodwinds (7)
| Status | Instrument | Path | BestNote | RMS | Peak | RecGain / Error |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `WORKING_AUDIBLE` | Alto Sax | `Logic/Sampler Instruments/09 Orchestral/01 Woodwinds/Alto Sax.exs` | `72` | `0.0683` | `0.2295` | `gain ~0.73` |
| `WORKING_AUDIBLE` | Clarinet Solo Legato | `Logic/Sampler Instruments/09 Orchestral/01 Woodwinds/Clarinet Solo Legato.exs` | `72` | `0.0339` | `0.1114` | `gain ~1.48` |
| `WORKING_AUDIBLE` | Clarinet Solo Staccato | `Logic/Sampler Instruments/09 Orchestral/01 Woodwinds/Clarinet Solo Staccato.exs` | `60` | `0.0607` | `0.1943` | `gain ~0.82` |
| `WORKING_AUDIBLE` | Clarinet Solo+ | `Logic/Sampler Instruments/09 Orchestral/01 Woodwinds/Clarinet Solo+.exs` | `55` | `0.0501` | `0.1524` | `gain ~1.0` |
| `WORKING_AUDIBLE` | Flute Solo Legato | `Logic/Sampler Instruments/09 Orchestral/01 Woodwinds/Flute Solo Legato.exs` | `72` | `0.0211` | `0.0694` | `gain ~2.0` |
| `WORKING_AUDIBLE` | Flute Solo Staccato | `Logic/Sampler Instruments/09 Orchestral/01 Woodwinds/Flute Solo Staccato.exs` | `72` | `0.0803` | `0.2423` | `gain ~0.62` |
| `WORKING_AUDIBLE` | Flute Solo+ | `Logic/Sampler Instruments/09 Orchestral/01 Woodwinds/Flute Solo+.exs` | `72` | `0.0619` | `0.2138` | `gain ~0.81` |

## Brass (19)
| Status | Instrument | Path | BestNote | RMS | Peak | RecGain / Error |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `WORKING_AUDIBLE` | French Horn Solo Legato | `Logic/Sampler Instruments/09 Orchestral/02 Brass/French Horn Solo Legato.exs` | `72` | `0.0489` | `0.1778` | `gain ~1.02` |
| `WORKING_AUDIBLE` | French Horn Solo Staccato | `Logic/Sampler Instruments/09 Orchestral/02 Brass/French Horn Solo Staccato.exs` | `72` | `0.1107` | `0.3442` | `gain ~0.45` |
| `WORKING_AUDIBLE` | French Horn Solo+ | `Logic/Sampler Instruments/09 Orchestral/02 Brass/French Horn Solo+.exs` | `67` | `0.1162` | `0.3653` | `gain ~0.43` |
| `WORKING_AUDIBLE` | French Horns Crescendo | `Logic/Sampler Instruments/09 Orchestral/02 Brass/French Horns Crescendo.exs` | `72` | `0.0170` | `0.0572` | `gain ~2.0` |
| `WORKING_AUDIBLE` | French Horns Legato | `Logic/Sampler Instruments/09 Orchestral/02 Brass/French Horns Legato.exs` | `60` | `0.0305` | `0.1591` | `gain ~1.64` |
| `WORKING_AUDIBLE` | French Horns Staccato | `Logic/Sampler Instruments/09 Orchestral/02 Brass/French Horns Staccato.exs` | `72` | `0.0783` | `0.3220` | `gain ~0.64` |
| `WORKING_AUDIBLE` | French Horns+ | `Logic/Sampler Instruments/09 Orchestral/02 Brass/French Horns+.exs` | `72` | `0.0941` | `0.3841` | `gain ~0.53` |
| `WORKING_AUDIBLE` | Full Brass Legato | `Logic/Sampler Instruments/09 Orchestral/02 Brass/Full Brass Legato.exs` | `67` | `0.0474` | `0.2162` | `gain ~1.06` |
| `WORKING_AUDIBLE` | Full Brass Staccato | `Logic/Sampler Instruments/09 Orchestral/02 Brass/Full Brass Staccato.exs` | `64` | `0.0858` | `0.3250` | `gain ~0.58` |
| `WORKING_AUDIBLE` | Full Brass+ | `Logic/Sampler Instruments/09 Orchestral/02 Brass/Full Brass+.exs` | `64` | `0.0866` | `0.3404` | `gain ~0.58` |
| `WORKING_AUDIBLE` | Trombones Legato | `Logic/Sampler Instruments/09 Orchestral/02 Brass/Trombones Legato.exs` | `64` | `0.0286` | `0.1281` | `gain ~1.75` |
| `WORKING_AUDIBLE` | Trombones Staccato | `Logic/Sampler Instruments/09 Orchestral/02 Brass/Trombones Staccato.exs` | `60` | `0.0825` | `0.3059` | `gain ~0.61` |
| `WORKING_AUDIBLE` | Trombones+ | `Logic/Sampler Instruments/09 Orchestral/02 Brass/Trombones+.exs` | `60` | `0.0882` | `0.3451` | `gain ~0.57` |
| `WORKING_AUDIBLE` | Trumpets Legato | `Logic/Sampler Instruments/09 Orchestral/02 Brass/Trumpets Legato.exs` | `67` | `0.0531` | `0.2427` | `gain ~0.94` |
| `WORKING_AUDIBLE` | Trumpets Staccato | `Logic/Sampler Instruments/09 Orchestral/02 Brass/Trumpets Staccato.exs` | `55` | `0.0984` | `0.4717` | `gain ~0.51` |
| `WORKING_AUDIBLE` | Trumpets+ | `Logic/Sampler Instruments/09 Orchestral/02 Brass/Trumpets+.exs` | `55` | `0.1291` | `0.6301` | `gain ~0.39` |
| `WORKING_AUDIBLE` | Tuba Solo Legato | `Logic/Sampler Instruments/09 Orchestral/02 Brass/Tuba Solo Legato.exs` | `36` | `0.0262` | `0.1439` | `gain ~1.91` |
| `WORKING_AUDIBLE` | Tuba Solo Staccato | `Logic/Sampler Instruments/09 Orchestral/02 Brass/Tuba Solo Staccato.exs` | `45` | `0.0652` | `0.2492` | `gain ~0.77` |
| `WORKING_AUDIBLE` | Tuba Solo+ | `Logic/Sampler Instruments/09 Orchestral/02 Brass/Tuba Solo+.exs` | `48` | `0.0723` | `0.2667` | `gain ~0.69` |

## Drums & Percussion (27)
| Status | Instrument | Path | BestNote | RMS | Peak | RecGain / Error |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `FAILED` | AP v1 Claps | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Claps/AP v1 Claps.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | AP v2 Claps | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Claps/AP v2 Claps.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | AP v3 Claps | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Claps/AP v3 Claps.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | AP v1 Claps | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Claps/Stereo/AP v1 Claps.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | AP v2 Claps | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Claps/Stereo/AP v2 Claps.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | AP v3 Claps | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Claps/Stereo/AP v3 Claps.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | AP v1 Cowbell | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Cowbell/AP v1 Cowbell.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | AP v1 Cowbell | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Cowbell/Stereo/AP v1 Cowbell.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | SoCal Kit Kick | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Kick/Stereo/SoCal Kit/SoCal Kit Kick.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | AP v1 Shaker | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Shaker/AP v1 Shaker.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | AP v2 Shaker | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Shaker/AP v2 Shaker.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | AP v3 Shaker | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Shaker/AP v3 Shaker.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | AP v1 Shaker | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Shaker/Stereo/AP v1 Shaker.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | AP v2 Shaker | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Shaker/Stereo/AP v2 Shaker.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | AP v3 Shaker | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Shaker/Stereo/AP v3 Shaker.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | SoCal Kit Snare | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Snare/Stereo/SoCal Kit/SoCal Kit Snare.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | AP v1 Sticks | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Sticks/AP v1 Sticks.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | AP v1 Sticks | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Sticks/Stereo/AP v1 Sticks.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | AP v1 Tambourine | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Tambourine/AP v1 Tambourine.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | AP v2 Tambourine | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Tambourine/AP v2 Tambourine.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | AP v3 Tambourine | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Tambourine/AP v3 Tambourine.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | AP v4 Tambourine | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Tambourine/AP v4 Tambourine.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | AP v1 Tambourine | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Tambourine/Stereo/AP v1 Tambourine.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | AP v2 Tambourine | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Tambourine/Stereo/AP v2 Tambourine.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | AP v3 Tambourine | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Tambourine/Stereo/AP v3 Tambourine.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | AP v4 Tambourine | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer Tambourine/Stereo/AP v4 Tambourine.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |
| `FAILED` | SoCal Kit | `Logic/Sampler Instruments/03 Drums & Percussion/04 Drum Kit Designer/Drum Kit Designer/Stereo/SoCal Kit.exs` | — | — | — | `code=-10868` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -10868.)) |

## iOS Instruments (6)
| Status | Instrument | Path | BestNote | RMS | Peak | RecGain / Error |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| `FAILED` | Acoustic Guitar KB | `GarageBand/Instrument Library/Sampler/Sampler Instruments/iOS Instruments/Acoustic Guitar KB.exs` | — | — | — | `code=-43` (The operation couldn’t be completed. (com.apple.coreaudio.avfaudio error -43.)) |
| `WORKING_AUDIBLE` | Brass Ensemble iOS KB | `GarageBand/Instrument Library/Sampler/Sampler Instruments/iOS Instruments/Brass Ensemble iOS KB.exs` | `67` | `0.0533` | `0.2788` | `gain ~0.94` |
| `WORKING_AUDIBLE` | Clarinet iOS KB | `GarageBand/Instrument Library/Sampler/Sampler Instruments/iOS Instruments/Clarinet iOS KB.exs` | `72` | `0.0407` | `0.1257` | `gain ~1.23` |
| `WORKING_AUDIBLE` | Flute iOS KB | `GarageBand/Instrument Library/Sampler/Sampler Instruments/iOS Instruments/Flute iOS KB.exs` | `72` | `0.0523` | `0.1963` | `gain ~0.96` |
| `WORKING_AUDIBLE` | French Horn iOS KB | `GarageBand/Instrument Library/Sampler/Sampler Instruments/iOS Instruments/French Horn iOS KB.exs` | `67` | `0.0378` | `0.1439` | `gain ~1.32` |
| `WORKING_AUDIBLE` | Vintage Strat KB | `GarageBand/Instrument Library/Sampler/Sampler Instruments/iOS Instruments/Vintage Strat KB.exs` | `48` | `0.0297` | `0.1544` | `gain ~1.68` |

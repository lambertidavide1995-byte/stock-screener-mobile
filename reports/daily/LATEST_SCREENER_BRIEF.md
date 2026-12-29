## 1. Riepilogo Universo & Breadth Tecnica

| Metrica | Valore | Dettaglio |
|---|---:|---|
| **Universo attivo / Analizzati** | **906 / 885** | 21 titoli esclusi per liquidità `< $15M/g` o storico `< 40` barre |
| **Salute strutturale** | **679** (`76.7%`) | 679 in trend sano vs 206 in `SLOW_DOWNTREND` (`23.3%`) |
| **Setup interessanti (`int == 1`)** | **75** (`8.5%`) | `68` Uptrend · `5` Reclaim · `1` Base Awakening · `1` Range |
| **Breakdown per Tier** | — | Core (`≥$150B`): **16 / 98** (`16.3%`) · Large (`$50–150B`): **24 / 219** (`11.0%`) · Mid (`$10–50B`): **35 / 568** (`6.2%`) |
| **Universo ADR** | **97** | **2** interessanti (`SKM` sc `70` `COMPRESSION`, `ONC` sc `68` `UP_MIGRATION`) |
| **Benchmark SPY** | **`$736.27`** | 1D `-0.31%` · 2W `+5.57%` · 1M `+1.09%` · 3M `-3.65%` |

### Distribuzione Regimi Multi-POC (1Y → 6M → 3M → 1M)

| Regime Multi-POC | Universo (`885`) | Quota | Interessanti (`75`) | Lettura Strutturale |
|---|---:|---:|---:|---|
| `UP_MIGRATION` (↑ Valore) | 265 | 29.9% | **53** (`70.7%`) | Regime dominante tra i setup selezionati |
| `COMPRESSION` (≈ Base) | 199 | 22.5% | **13** (`17.3%`) | Basi strette pronte a sbloccarsi su espansione volumi |
| `MIXED` (↔ Mista) | 189 | 21.4% | 0 | Nessuna direzionalità netta del baricentro volumi |
| `DOWN_MIGRATION` (↓ Calo) | 179 | 20.2% | 0 | Vecchi nodi di volume sopra il prezzo come resistenze |
| `REVERSAL_UP` (↺ Risalita) | 53 | 6.0% | **9** (`12.0%`) | Recupero del POC 1M sopra il 3M dopo fase correttiva |

### Rotazione Settoriale (ETF GICS vs SPY)

| ETF | Settore | 2W% | 1M% | RS 1M vs SPY | 3M% | RS 3M vs SPY | Setup `int == 1` |
|---|---|---:|---:|---:|---:|---:|---:|
| **XLC** | Communication Services | `+6.59%` | `+7.95%` | **`+6.9pp`** | `+4.08%` | `+7.7pp` | 4 |
| **XLK** | Information Technology | `+8.56%` | `+3.84%` | **`+2.8pp`** | `-14.50%` | `-10.8pp` | **27** |
| **XLE** | Energy | `+8.29%` | `+2.34%` | **`+1.2pp`** | `+2.55%` | `+6.2pp` | 5 |
| **XLI** | Industrials | `+4.30%` | `+2.16%` | **`+1.1pp`** | `0.00%` | `+3.6pp` | **17** |
| **XLRE** | Real Estate | `+3.05%` | `+1.65%` | `+0.6pp` | `+8.54%` | `+12.2pp` | 2 |
| **XLU** | Utilities | `+3.42%` | `-0.32%` | `-1.4pp` | `+9.77%` | **`+13.4pp`** | 1 |
| **XLY** | Consumer Discretionary | `+2.59%` | `-1.29%` | `-2.4pp` | `+8.49%` | `+12.1pp` | 3 |
| **XLV** | Health Care | `+1.86%` | `-1.35%` | `-2.4pp` | `+6.43%` | `+10.1pp` | 10 |
| **XLF** | Financials | `+4.30%` | `-2.08%` | `-3.2pp` | `+3.63%` | `+7.3pp` | 4 |
| **XLP** | Consumer Staples | `+0.21%` | `-3.71%` | `-4.8pp` | `+9.03%` | `+12.7pp` | 1 |
| **XLB** | Materials | `+1.79%` | `-4.16%` | `-5.2pp` | `+1.79%` | `+5.4pp` | 1 |

* **Sintesi rotazione:** leadership 1M concentrata su **XLC** (`+6.9pp`), rimbalzo rapido su **XLK** (`+8.56%` 2W, `+2.8pp` 1M dopo `-14.50%` 3M) e forza su **XLE** (`+8.29%` 2W) e **XLI** (`+1.1pp` 1M). I vincitori 3M difensivi (**XLU** `+13.4pp`, **XLP** `+12.7pp`, **XLRE** `+12.2pp`, **XLY** `+12.1pp`) consolidano a 1M. Quasi il **59%** dei setup interessanti si concentra in **IT (27)** e **Industrials (17)**, seguiti da **Health Care (10)**.

### Confronto con Seduta Precedente & Delta Universo

* **Confronto report giornalieri (`reports/daily/`):** nessun report di una seduta di borsa precedente è archiviato in `reports/daily/` (primo brief giornaliero completo per il `2026-12-29`). Il delta puntuale di punteggio (`Δsc`) e i cambi di regime Multi-POC verranno tracciati dalla prossima seduta utile.
* **Nuovi ingressi universo ≥ $10B (`radar_runs` vs `2026-12-23`, +7 nel run delle `23:03`):** `AM`, `BWA`, `FLEXV`, `LFUS`, `OC`, `PAYP`, `STN`. Nessuno rientra ancora nei setup `int == 1`; il più vicino è `LFUS` (`sc=69`, `REVERSAL_UP` + `CLUSTER`, `RS 1M +2.4pp`), seguito da `OC` e `STN` (`sc=59`). (`FLEXV` e `PAYP` non risultano negli 885 analizzati per filtri di liquidità/storico barre.)
* **Uscite universo ≥ $10B (−3 vs `2026-12-23`):** `DRS`, `SNAP`, `ZETA`.
* **Nota tecnica di build:** il presente ricalcolo delle `23:19` è il secondo run odierno rispetto al run delle `23:03` e riporta quindi `0` ingressi / `0` uscite incrementali nei KPI di `screener_radar.json`.

---

## 2. Top 12 Titoli Interessanti (`int == 1`, ordinati per Score & RS 1M)

| # | Ticker | Settore · Tier (Cap) | Prezzo (1D / 5D) | Score | Migrazione Multi-POC | Trend · Zona | RS 1M / 3M | RVOL 1D / 3D · RSI |
|---:|---|---|---:|---:|---|---|---:|---:|
| 1 | **IONQ** | IT · Mid (`$13.7B`) | `$32.05` (`+8.39%` / `-11.54%`) | **100** | `COMPRESSION` (`3.4%` / `0.4 ATR`) | `BASE_AWAKENING` · `CLUSTER` (5 liv.) | `+27.3pp` / `-23.4pp` | **`2.75×`** / `0.91×` · `52.8` |
| 2 | **BEP** | Util. · Mid (`$23.2B`) | `$37.07` (`+6.92%` / `+2.15%`) | **88** | `REVERSAL_UP` (`+4.7 ATR`) | `UPTREND` · `VAH_BREAK` (`$36.55`) | `+17.2pp` / `+36.0pp` | **`1.50×`** / **`3.64×`** · `67.4` |
| 3 | **CVNA** | Discr. · Large (`$88.2B`) | `$79.76` (`-0.20%` / `-1.59%`) | **76** | `UP_MIGRATION` (`+5.3 ATR`) | `UPTREND` · `POC_AREA` (`$79.27`) | `+12.7pp` / `+29.0pp` | **`1.57×`** / `0.57×` · `60.5` |
| 4 | **TPR** | Discr. · Mid (`$25.7B`) | `$133.83` (`+2.29%` / `+8.68%`) | **75** | `REVERSAL_UP` (`+1.3 ATR`) | `RECLAIM` · `VAH_BREAK` (`$129.77`) | `+3.5pp` / `+20.9pp` | **`1.11×`** / **`1.64×`** · `64.1` |
| 5 | **SNOW** | IT · Large (`$107.7B`) | `$303.62` (`+0.43%` / `+2.26%`) | **74** | `UP_MIGRATION` (`+9.8 ATR`) | `UPTREND` · `CLUSTER` (3 liv.) | `+8.8pp` / `-4.4pp` | `0.64×` / `0.55×` · `57.0` |
| 6 | **APH** | IT · Core (`$195.1B`) | `$78.38` (`-0.78%` / `-1.05%`) | **73** | `UP_MIGRATION` (`+1.6 ATR`) | `UPTREND` · `CLUSTER` (4 liv.) | `+3.2pp` / `-3.4pp` | `0.45×` / `0.48×` · `52.2` |
| 7 | **CSCO** | IT · Core (`$521.2B`) | `$134.95` (`+2.08%` / `+2.62%`) | **72** | `UP_MIGRATION` (`+12.2 ATR`) | `UPTREND` · `VAH_BREAK` (`$133.91`) | **`+38.0pp`** / `+29.8pp` | `0.59×` / `0.74×` · `76.2` |
| 8 | **PANW** | IT · Core (`$410.6B`) | `$507.71` (`+1.52%` / `+2.93%`) | **72** | `UP_MIGRATION` (`+14.8 ATR`) | `UPTREND` · `VAH_BREAK` (`$499.14`) | **`+37.3pp`** / `+34.4pp` | `0.81×` / `0.47×` · `73.3` |
| 9 | **ANET** | IT · Core (`$296.5B`) | `$232.72` (`-0.84%` / `+0.89%`) | **72** | `UP_MIGRATION` (`+5.7 ATR`) | `UPTREND` · `VAH_BREAK` (`$220.65`) | **`+32.1pp`** / `+18.4pp` | `0.65×` / `0.60×` · `67.7` |
| 10 | **SHOP** | Ind.† · Core (`$231.1B`) | `$177.28` (`+1.26%` / `+2.09%`) | **72** | `UP_MIGRATION` (`+5.7 ATR`) | `UPTREND` · `VAH_BREAK` (`$173.22`) | `+23.9pp` / `+23.2pp` | `0.28×` / `0.64×` · `65.7` |
| 11 | **META** | Comm. · Core (`$1,863.8B`) | `$722.07` (`-0.97%` / `-0.06%`) | **72** | `UP_MIGRATION` (`+2.2 ATR`) | `UPTREND` · `VAH_BREAK` (`$700.77`) | `+13.7pp` / `+1.4pp` | `0.61×` / `0.53×` · `63.0` |
| 12 | **GE** | Ind. · Core (`$371.2B`) | `$354.47` (`-1.33%` / `+1.50%`) | **72** | `REVERSAL_UP` (`+3.2 ATR`) | `UPTREND` · `VAH_BREAK` (`$348.26`) | `+8.3pp` / `+15.2pp` | `0.60×` / `0.69×` · `59.5` |

*†Nota classificazione: `SHOP` (e-commerce/pagamenti) è mappata su `Industrials / XLI` dallo scanner sorgente. A pari punteggio `sc=72` figura anche `#13 TMO` (`$729.65`, `UP_MIGRATION`, `VAH_BREAK`, `RS 1M +5.7pp`, `RVOL 0.56×`).*

### Livelli Operativi (Struttura 5Y): Limiti a Ribasso della Rottura, Target (T1 / T2) & R:R

| # | Ticker | Prezzo | Persistenza (10g) | POC 5Y / 3Y / 1Y | Limite Rottura Tattico (`Stop T`) | Limite Rottura Strutturale (`Stop S`) | Target 1 (`T1`) | Target 2 (`T2`) | R:R (`T1 / T2`) |
|---:|---|---:|---|---|---|---|---|---|---:|
| 1 | **IONQ** | `$32.05` | `IN RAFF.` (`4/10`, stk 1) | `$40.2 / $41.4 / $33.0` | **`$30.28`** (`-5.5%` · Sotto EMA21) | `$28.15` (`-12.2%` · Sotto VAL 1M) | **`$34.45`** (`+7.5%` · VAH 1M) | `$40.20` (`+25.4%` · **POC 5Y**) | `1.4× / 4.6×` |
| 2 | **BEP** | `$37.07` | **`ROCCIA`** (`8/10`, stk 3) | `$28.4 / $28.5 / $34.6` | **`$36.23`** (`-2.3%` · Sotto VAH 1M) | `$34.23` (`-7.7%` · Sotto POC 1Y) | **`$39.65`** (`+7.0%` · Est. +2.0 ATR) | `$41.95` (`+13.2%` · **Max 5Y**) | `3.1× / 5.8×` |
| 3 | **CVNA** | `$79.76` | `CONFERMATO` (`7/10`, stk 1) | `$1.6 / $9.0 / $65.7` | **`$76.42`** (`-4.2%` · Sotto EMA21) | `$73.62` (`-7.7%` · Sotto VAL 1M) | **`$84.85`** (`+6.4%` · Est. +2.0 ATR) | `$97.38` (`+22.1%` · Max 52w) | `1.5× / 5.3×` |
| 4 | **TPR** | `$133.83` | `IN RAFF.` (`3/10`, stk 2) | `$42.1 / $42.0 / $130.7` | **`$128.73`** (`-3.8%` · Sotto VAH 1M) | `$123.89` (`-7.4%` · Sotto EMA50) | **`$145.32`** (`+8.6%` · VAH 1Y) | `$151.59` (`+13.3%` · Est. VA/+3.8 ATR) | `2.3× / 3.5×` |
| 5 | **SNOW** | `$303.62` | **`ROCCIA`** (`8/10`, stk **8**) | `$154.2 / $162.0 / $174.9` | **`$295.65`** (`-2.6%` · Sotto AVWAP Q) | `$276.39` (`-9.0%` · Sotto VAL 1M) | **`$328.16`** (`+8.1%` · Est. +2.0 ATR) | `$384.56` (`+26.7%` · Max 52w) | `3.1× / 10.2×` |
| 6 | **APH** | `$78.38` | `CONFERMATO` (`6/10`, stk 1) | `$18.7 / $33.9 / $73.3` | **`$76.71`** (`-2.1%` · Sotto POC 1M) | `$75.20` (`-4.1%` · Sotto EMA200) | **`$82.55`** (`+5.3%` · VAH 3M) | `$89.93` (`+14.7%` · Max 52w) | `2.5× / 6.9×` |
| 7 | **CSCO** | `$134.95` | `CONFERMATO` (`6/10`, stk 4) | `$48.1 / $49.2 / $78.3` | **`$130.77`** (`-3.1%` · Sotto POC 1M) | `$113.65` (`-15.8%` · Sotto VAL 1M) | **`$143.70`** (`+6.5%` · Blue Sky 5Y) | `$153.08` (`+13.4%` · Est. VA/+3.8 ATR) | `2.1× / 4.3×` |
| 8 | **PANW** | `$507.71` | `IN RAFF.` (`5/10`, stk 2) | `$86.1 / $166.0 / $163.0` | **`$494.17`** (`-2.7%` · Sotto VAH 1M) | `$431.18` (`-15.1%` · Sotto VAL 1M) | **`$547.49`** (`+7.8%` · Blue Sky 5Y) | `$579.32` (`+14.1%` · Est. VA/+3.8 ATR) | `2.9× / 5.3×` |
| 9 | **ANET** | `$232.72` | `CONFERMATO` (`5/10`, stk 3) | `$31.9 / $66.1 / $141.4` | **`$222.64`** (`-4.3%` · Sotto EMA9) | `$197.53` (`-15.1%` · Sotto EMA50) | **`$251.47`** (`+8.1%` · Est. +2.0 ATR) | `$266.47` (`+14.5%` · Est. VA/+3.8 ATR) | `1.9× / 3.4×` |
| 10 | **SHOP** | `$177.28` | **`ROCCIA`** (`9/10`, stk 1) | `$36.6 / $112.3 / $117.8` | **`$171.08`** (`-3.5%` · Sotto VAH 1M) | `$164.37` (`-7.3%` · Sotto POC 3M) | **`$194.42`** (`+9.7%` · Est. +2.0 ATR) | `$208.12` (`+17.4%` · Est. VA/+3.8 ATR) | `2.8× / 5.0×` |
| 11 | **META** | `$722.07` | `CONFERMATO` (`3/10`, stk 1) | `$195.6 / $610.9 / $614.4` | **`$707.69`** (`-2.0%` · Sotto EMA9) | `$661.24` (`-8.4%` · Sotto EMA50) | **`$779.82`** (`+8.0%` · Max 52w) | `$813.00` (`+12.6%` · Est. VA/+3.8 ATR) | `4.0× / 6.3×` |
| 12 | **GE** | `$354.47` | `CONFERMATO` (`6/10`, stk 4) | `$26.5 / $166.0 / $315.4` | **`$347.55`** (`-2.0%` · Sotto EMA9) | `$330.81` (`-6.7%` · Sotto EMA50) | **`$372.94`** (`+5.2%` · Est. +2.0 ATR) | `$388.84` (`+9.7%` · Max 52w) | `2.7× / 5.0×` |

> [!NOTE]
> **Come leggere i livelli (database rolling 5Y: `2021-12-30 → 2026-12-29`):** `Stop T` è il limite a ribasso che invalida la rottura/rimbalzo tattico (buffer `−0.25 ATR` sotto il supporto chiave); `Stop S` è il livello di rottura strutturale (include ancore `3Y/5Y` ed `EMA200` su 5 anni); `T1` e `T2` agganciano resistenze strutturali reali fino a `5Y` (`VAH`, `POC 5Y`, `Max 5Y` — nota come `IONQ` veda il vero muro `POC 5Y` a `$40.20` e `BEP` il `Max 5Y` a `$41.95`); `Blue Sky 5Y` compare solo sui veri massimi quinquennali (`CSCO`, `PANW`).

---

## 2B. Persistenza & Resilienza del Segnale (Ultime 10 Sedute: 15–29 Dic)

Per distinguere i titoli che **confermano stabilmente un punteggio alto** su più sedute dai picchi isolati di giornata (come `IONQ`, salito oggi da `0 → 100` sull'annuncio indice), la tabella ordina i titoli più resilienti per continuità, streak e stabilità del range di punteggio:

| # | Ticker | Settore | Badge | Giorni `int` (5g / 10g) | Streak | Media 5g (Range) | Score Oggi | Stop Tattico | Target T1 | R:R |
|---:|---|---|---|---:|---:|---:|---:|---|---|---:|
| 1 | **MOD** | Industrials | **`ROCCIA`** | `5/5` · **`10/10`** | **10g** | `70.0` (`70–70`) | `70` (`+0`) | `$250.79` (`-1.2%`) | `$266.18` (`+4.9%`) | **`4.2×`** |
| 2 | **MRNA** | Health Care | `CONFERMATO` | `5/5` · **`10/10`** | **10g** | `63.8` (`63–64`) | `64` (`+1`) | `$236.64` (`-5.7%`) | `$282.50` (`+12.5%`) | `2.2×` |
| 3 | **IBM** | IT | **`ROCCIA`** | `5/5` · **`9/10`** | **9g** | `68.0` (`68–68`) | `68` (`+0`) | `$279.18` (`-1.9%`) | `$296.09` (`+4.1%`) | `2.2×` |
| 4 | **AXON** | Industrials | `CONFERMATO` | `5/5` · **`9/10`** | **9g** | `68.0` (`68–68`) | `68` (`+0`) | `$399.21` (`-7.1%`) | `$457.43` (`+6.5%`) | `0.9×` |
| 5 | **V** | Financials | `CONFERMATO` | `5/5` · **`9/10`** | **8g** | `68.0` (`67–72`) | `67` (`+0`) | `$437.62` (`-2.1%`) | `$460.46` (`+3.0%`) | `1.5×` |
| 6 | **SNOW** | IT | **`ROCCIA`** | `5/5` · **`8/10`** | **8g** | **`74.0`** (`74–74`) | `74` (`+0`) | `$295.65` (`-2.6%`) | `$328.16` (`+8.1%`) | **`3.1×`** |
| 7 | **NUE** | Materials | `CONFERMATO` | `5/5` · **`8/10`** | **8g** | `69.6` (`68–76`) | `68` (`+0`) | `$274.12` (`-3.4%`) | `$299.43` (`+5.5%`) | `1.6×` |
| 8 | **HUM** | Health Care | `CONFERMATO` | `5/5` · **`8/10`** | **7g** | `68.2` (`68–69`) | `68` (`+0`) | `$434.14` (`-2.5%`) | `$462.87` (`+3.9%`) | `1.5×` |
| 9 | **LDOS** | Industrials | **`ROCCIA`** | `5/5` · **`7/10`** | **7g** | **`72.0`** (`69–74`) | `69` (`+0`) | `$136.53` (`-2.3%`) | `$143.56` (`+2.7%`) | `1.2×` |
| 10 | **BEP** | Utilities | **`ROCCIA`** | `4/5` · **`8/10`** | `3g` | `70.0` (`38–88`) | `88` (`+18`) | `$36.23` (`-2.3%`) | `$39.65` (`+7.0%`) | **`3.1×`** |
| 11 | **SHOP** | Industrials† | **`ROCCIA`** | `4/5` · **`9/10`** | `1g` | **`74.0`** (`42–92`) | `72` (`+30`) | `$171.08` (`-3.5%`) | `$194.42` (`+9.7%`) | **`2.8×`** |
| 12 | **RBC** | Industrials | **`ROCCIA`** | `4/5` · **`7/10`** | `4g` | `67.2` (`64–68`) | `68` (`+0`) | `$522.72` (`-2.1%`) | `$574.05` (`+7.5%`) | **`3.5×`** |

* **Sintesi Resilienza:** tra i titoli presenti anche nella Top 12 di giornata, **`SNOW`** (`8/10`, streak 8g, score immobile a `74`), **`BEP`** (`8/10`) e **`SHOP`** (`9/10`) sono gli unici con profilo **`ROCCIA`**, affiancati da **`MOD`** (`10/10`, `R:R 4.2×`), **`IBM`** (`9/10`), **`V`** (`9/10`) e **`RBC`** (`7/10`, `R:R 3.5×`) come titoli ad altissima stabilità strutturale del segnale.

> [!WARNING]
> **Validità dei volumi di fine anno:** Solo 4 titoli su 12 (`IONQ`, `BEP`, `CVNA`, `TPR`) registrano `RVOL > 1.0×` nella seduta o sulla mediana 3G — e i volumi di `BEP` includono un effetto tecnico da unificazione azionaria `BEP`+`BEPC` del 24 dicembre. Tutti i titoli dal #5 al #12 scambiano con `RVOL 1D/3D` tra `0.28×` e `0.81×`: costruttivo per le compressioni su supporto (`SNOW`, `APH`), ma **non ancora confermato** per i breakout sopra VAH (`CSCO`, `PANW`, `ANET`, `SHOP`, `META`, `GE`).

---

## 3. Schede Operative & Catalizzatori Verificati (Top 10)

### 1. **IONQ** — Score `100` (`[36, 30, 20, 14, 0]`) · Risveglio da Compressione 5 Livelli
* **Struttura prezzo/volumi:** Compressione eccezionale di 5 livelli in `3.4%` (`0.4 ATR`): POC 1Y `$32.96`, POC 6M `$32.25`, POC 3M `$31.93`, POC 1M `$31.87`, AVWAP Q `$31.50`. Dopo un drawdown a 5G (`-11.54%`), il rimbalzo `+8.39%` riporta il prezzo sopra EMA9 (`$31.65`), EMA21 (`$30.96`) ed EMA50 (`$31.52`) con RSI neutro (`52.8`); resta però sotto EMA200 (`$38.56`).
* **Catalizzatore & validità volumi:** L'impennata con **RVOL 1D `2.75×`** (`$930.7M/g`) è innescata dall'annuncio di S&P Dow Jones Indices (29 dicembre) dell'ingresso nell'**S&P MidCap 400** effettivo pre-market **4 gennaio 2027**, che attiva flussi passivi obbligatori di ETF e fondi indice. Sul piano operativo, Q3 2026 record (`$173.8M`, `+336%` YoY dopo l'acquisizione della fonderia **SkyWater Technology** completata a metà 2026), guidance FY2026 alzata a `$505M–$515M`, backlog `> $1.2B` e capacità produttiva 2027 (*Superion 256*) indicata come esaurita.
* **Rischi & livelli operativi:** Volatilità molto elevata (`ATR% 8.47%`), perdite operative profonde (utile netto contabile distorto da rivalutazioni non-cash di warrant), multipli tirati, rischio diluizione/resale e possibile *sell-the-news* post-ribilanciamento del 4 gennaio. Prossimi earnings Q4 stimati **24 febbraio 2027**. Supporto chiave: cluster `$31.50–$31.90` (invalidazione sotto VAL `$28.83`); resistenze: VAH `$34.45`, poi EMA200 `$38.56`.

### 2. **BEP** — Score `88` (`[30, 24, 20, 14, 0]`) · Breakout VAH con Inversione POC
* **Struttura prezzo/volumi:** Forte `REVERSAL_UP` (POC 3M `$28.69` → POC 1M `$34.73`, `+4.7 ATR`) e breakout sopra **VAH `$36.55`** (`+6.92%` 1D, `RS 1M +17.2pp`, `RS 3M +36.0pp`), con piena gerarchia rialzista EMA (`9/21/50/200`: `$35.52 / $34.50 / $32.83 / $31.64`).
* **Catalizzatore & validità volumi:** **Elemento cruciale emerso dalla verifica:** il 22 dicembre 2026 Brookfield Renewable ha chiuso la **semplificazione societaria** fondendo la doppia struttura (`BEP` L.P. + `BEPC`) nell'unica entità corporate **Brookfield Renewable Partners Inc.**; le azioni unificate di Classe A (conversione 1:1) hanno iniziato a negoziare sotto il singolo ticker **`BEP` dal 24 dicembre 2026**. L'eliminazione del modello fiscale K-1 apre il titolo a ETF e indici mainstream, ma spiega in larga parte l'anomalia **RVOL 3D `3.64×`** (`1D 1.50×`), che mescola reale re-rating e consolidamento tecnico dei volumi ex-BEPC. Fondamentali solidi: Q3 2026 FFO `$346M` (`$0.51/unità`, `+15%` YoY), pipeline `~90 GW`, integrazione **Aypa Power** (battery storage) e **Boralex**, liquidità `> $5.1B`, yield `~4.3%` con target crescita distribuzioni `+5–9%`.
* **Rischi & livelli operativi:** Perdita netta GAAP Q3 (`-$314M` da ammortamenti), rischio esecuzione su piano capex `$11B+` in 5 anni, volatilità post-fusione e breve termine tirato (`RSI 67.4`, `Spinta 9>21`). Prossimi earnings Q4/FY26 confermati il **29 gennaio 2027** (consenso FFO FY `~$2.23`). Evitare inseguimenti sul picco: monitorare tenuta/retest in area VAH `$36.55` o EMA9 `$35.52` (supporto strutturale POC 1M `$34.73`).

### 3. **CVNA** — Score `76` (`[26, 24, 12, 14, 0]`) · Pullback Ordinato su POC 1M
* **Struttura prezzo/volumi:** Migrazione rialzista regolare (`1Y $65.73 → 3M $71.55 → 1M $79.27`, `+5.3 ATR`) in uptrend sano sopra tutte le EMA (`EMA200 $71.48`). Chiusura piatta (`-0.20%`) esattamente a contatto con **POC 1M (`$79.27`)** ed **EMA9 (`$79.48`)**, RSI bilanciato (`60.5`) e RS robusta (`+12.7pp` 1M / `+29.0pp` 3M).
* **Catalizzatore & validità volumi:** **RVOL 1D `1.57×`** su candela di assorbimento (mentre RVOL 3D è `0.57×` per settimana natalizia), a segnalare interesse attivo nell'area di equilibrio mensile. Lato fondamentale: Q3 2026 con ricavi `> $8B` e unità retail `+39%` YoY (`> 217.000` veicoli).
* **Rischi & livelli operativi:** Tre campanelli d'allarme concreti emersi dalle verifiche: (1) dibattito sulla compressione del **GPU** (*Gross Profit Per Unit*) e peso rilevante dei ricavi da originazione/vendita prestiti auto; (2) ridotta granularità nella guidance forward pluritrimestrale; (3) **vendite insider persistenti** (CFO Mark Jenkins `~$4.66M` il 1° dicembre; COO Ben Huston e amministratori via piani 10b5-1, senza acquisti open-market). Earnings Q4 stimati tra il **17 e il 25 febbraio 2027**. Livello operativo: tenuta di `$77.06–$79.27` (EMA21 / POC 1M) per breakout sopra VAH `$81.66`; stop strutturale sotto VAL `$74.26`.

### 4. **TPR** — Score `75` (`[30, 24, 12, 9, 0]`) · Reclaim Valore & Breakout VAH con Volumi Genuini
* **Struttura prezzo/volumi:** `REVERSAL_UP` (POC 3M `$116.44` → POC 1M `$121.78`) con **incrocio rialzista EMA 9>21** (`$126.82 > $125.47`), superamento netto sia della **VAH (`$129.77`)** sia della **EMA200 (`$129.93`)** e forte spinta settimanale (`+8.68%` 5D, `RSI 64.1`).
* **Catalizzatore & validità volumi:** È il **breakout più pulito lato volumi** della Top 12 in settimana festiva: **RVOL 1D `1.11×` e RVOL 3D `1.64×`** (`$450.4M/g`) confermano accumulazione organica. Catalizzatori fondamentali: sovraperformance del brand **Coach** (`~+16%` YoY) che ha anticipato di due anni i target dell'Investor Day, guidance FY2027 a `$8.5B–$8.6B` di ricavi ed EPS adj. `$8.25–$8.35`, massiccio piano di ritorno agli azionisti da **`$2.0B`** (di cui **`$1.7B` in buyback**) e revisioni stime al rialzo (upgrade Zacks *Strong Buy*).
* **Rischi & livelli operativi:** Concentrazione eccessiva su Coach con **Kate Spade** ancora debole, guidance che già incorpora una fascia dazi USA al ~20% (rischio compressione margini in caso di inasprimenti) e impiego aggressivo di cassa nei buyback su prezzi elevati. Prossimi earnings Q2 FY2027 (stagione holiday) attesi il **4 febbraio 2027** pre-market. Supporto chiave: retest `$129.80–$130.70` (VAH / EMA200 / POC 1Y); invalidazione sotto EMA21 `$125.47`.

### 5. **SNOW** — Score `74` (`[36, 24, 0, 14, 0]`) · Cluster 3 Livelli in Uptrend
* **Struttura prezzo/volumi:** Ampia migrazione 1Y→1M (`$174.88 → $295.70`, `+9.8 ATR`) seguita da consolidamento ordinato su **cluster a 3 livelli** (`POC 3M $295.88`, `POC 1M $295.70`, `AVWAP Q $299.23`), appena sopra VAH (`$303.40`) con `RSI 57.0` ed EMA tutte inclinate positivamente (`EMA200 $274.72`).
* **Catalizzatore & validità volumi:** Trimestrale Q3 FY27 (inizio dicembre) brillante: ricavi totali `$1.74B` (`+43%` YoY), product revenue `$1.68B` (`+45%` YoY, 4° trimestre consecutivo di accelerazione), NRR risalito al `129%`, margine operativo non-GAAP record (`16.6%`) e guidance FY27 alzata di `$162M` a `$6.232B`. Spinta strutturale dagli agenti AI proprietari (**CoWork** / **CoCo**) e dalla **riclassificazione nel Russell Top 200 Index** a dicembre 2026. **Volumi sottili** (`RVOL 1D 0.64×`, `3D 0.55×`): tipica fase di contrazione festiva in base, da validare con espansione a inizio gennaio.
* **Rischi & livelli operativi:** **Transizione CFO** annunciata contestualmente ai conti (sotto scrutinio per disciplina sui margini), costi di calcolo/inferenza AI potenzialmente diluitivi sul gross margin prodotto, volatilità tipica del modello *consumption-based* e multipli elevati. Area operativa: accumulo/difesa sul cluster `$295.50–$299.20`; trigger di accelerazione solo con chiusura sopra `$304–$306` accompagnata da `RVOL ≥ 1.3×`.

### 6. **APH** — Score `73` (`[36, 24, 0, 9, 4]`) · Compressione 4 Livelli Pre-Buyback `$4B`
* **Struttura prezzo/volumi:** Pullback a bassa volatilità su **cluster a 4 livelli** (`POC 6M $79.17`, `AVWAP Q $78.39`, `POC 1M $77.34`, `POC 3M $77.33`), con EMA 9/21/50 compresse in meno di `$0.60` (`$77.30–$77.89`), appena sopra EMA200 (`$76.80`) e RSI scarico (`52.2`).
* **Catalizzatore & validità volumi:** Q3 2026 record (`$10.2B`, `+65%` YoY / `+37%` organico, IT datacom `> +100%` su AI data center), EPS `$0.80` (`+11%` vs consenso), ordini `$12.2B` (**book-to-bill `1.19:1`**), margine operativo `~29%`, FCF `$1.6B`. Guidance Q4 a `$10.3B–$10.5B`. **Catalizzatore imminente:** dal **1° gennaio 2027** entra in vigore il nuovo piano di **buyback da `$4B`** su 3 anni (affiancato al dividendo alzato del `20%` a `$0.15` post-split 2:1). M&A molto attivo: chiusa **Empire Electronics**, firmati accordi per **AdvancedPCB**, **Dexgreen** e **Humanetics Sensors** (linea di credito estesa a `$5.0B`). **Volumi molto bassi** (`RVOL 1D 0.45×`, `3D 0.48×`), coerenti con compressione pre-evento.
* **Rischi & livelli operativi:** Rischio integrazione delle acquisizioni multiple sui margini record, sensibilità a un eventuale rallentamento del capex AI hyperscaler, vendite insider dopo il rally e valutazione piena (`~21–22×` forward P/E). Earnings Q4 confermati il **27 gennaio 2027** pre-market. Livelli: trigger rialzista al superamento con volumi di `$79.20–$80.21` (POC 6M / VAH); supporto critico EMA200 `$76.80`.

### 7. **CSCO** — Score `72` (`[30, 24, 0, 14, 4]`) · Leader RS Core IT, Esteso nel Breve
* **Struttura prezzo/volumi:** Leader assoluto di forza relativa 1M della Top 12 (**`+38.0pp`** vs SPY, `+29.8pp` 3M) con migrazione POC enorme (`1Y $78.27 → 1M $131.86`, `+12.2 ATR`) e breakout VAH (`$133.91`). Tuttavia mostra **ipercomprato evidente (`RSI 76.2`)** su **volumi festivi modesti (`RVOL 1D 0.59×`, `3D 0.74×`)**.
* **Catalizzatore & validità volumi:** Q1 fiscale esplosivo (`$18.5B`, `+24%` YoY, ritmo massimo da oltre 10 anni; EPS adj. `+40%` a `$1.40`; networking `> $11.1B`), con management che indica vendite di infrastruttura AI verso hyperscaler verso **`$9B` nell'esercizio** (più che raddoppiate, ~12% dei ricavi) e progressiva integrazione software/sicurezza di Splunk. Breakout di fine anno privo però di spinta volumetrica istituzionale.
* **Rischi & livelli operativi:** Compressione del margine lordo prodotto (mix hardware + rincaro memorie), impegni d'acquisto saliti verso `$22B` (rischio cancellazioni/rinvii ordini hyperscaler), multiplo oltre `24×` forward P/E e forte estensione tecnica. Earnings Q2 FY27 attesi attorno al **10–17 febbraio 2027**. Operatività: non inseguire sopra `$135`; attendere eventuale rientro verso POC 1M `$131.86` o EMA9 `$129.45` (supporto EMA21 `$121.50`).

### 8. **PANW** — Score `72` (`[30, 24, 0, 14, 4]`) · Breakout Cybersecurity Post-Quantum, Ipercomprato
* **Struttura prezzo/volumi:** Migrazione Multi-POC più ampia dell'intera lista (`1Y $162.95 → 1M $457.96`, `+14.8 ATR`), `RS 1M +37.3pp` / `3M +34.4pp` e chiusura sopra VAH (`$499.14`). Come `CSCO`, è tecnicamente tirata (`RSI 73.3`) su volumi sotto media (`RVOL 1D 0.81×`, `3D 0.47×`).
* **Catalizzatore & validità volumi:** Q1 FY27 (fine novembre) sopra attese: ricavi `$3.44B` (`+39%` YoY), NGS ARR `$9.73B` (`+66%` YoY), EPS `$1.05`; guidance FY27 alzata a `$14.52B–$14.57B` ed EPS `$4.26–$4.30` (target margine FCF `≥ 40%` entro FY28). **Forte catalizzatore settoriale di inizio dicembre:** direttiva congiunta **NSA + Big Tech** per accelerare la migrazione alla **crittografia post-quantum**. M&A: annunciata acquisizione all-stock da **`$4.5B` di Applied Compute** + tuck-in **Terra Security**.
* **Rischi & livelli operativi:** Valutazione *priced for perfection* (`> 110×` forward P/E), diluizione azionaria e pressione temporanea sui margini operativi (fino a ~100 bps nel FY27) legata ad Applied Compute, vendite 10b5-1 di fine dicembre del management (CFO). Earnings Q2 FY27 attesi attorno al **16 febbraio 2027**. Preferibile attendere consolidamento/retest tra VAH `$499.14` ed EMA9 `$488.07`.

### 9. **ANET** — Score `72` (`[30, 24, 0, 14, 4]`) · Networking AI Open Ethernet in Breakout
* **Struttura prezzo/volumi:** Uptrend pulito (`1Y $141.35 → 1M $194.39`, `+5.7 ATR`), `RS 1M +32.1pp`, chiusura sopra VAH (`$220.65`) con lieve pausa giornaliera (`-0.84%`) e `RSI 67.7`, ma su volumi natalizi bassi (`RVOL 1D 0.65×`, `3D 0.60×`).
* **Catalizzatore & validità volumi:** Guidance Q4 2026 a `$3.9B–$4.0B` (trimestrale attesa a febbraio 2027). Alla Barclays Global Tech Conference di dicembre il management ha indicato crescita ricavi **FY2027 al `38–40%`** (`~$18.5B`, margine operativo `~49%`), con vendite AI networking viste raddoppiare da `~$3.5B` (2026) a **`~$7B` nel 2027** su oltre 100 clienti Etherlink AI (*Open Ethernet*). La rimozione dal Russell Top 50 a inizio dicembre è risultata un mero ribilanciamento tecnico.
* **Rischi & livelli operativi:** Multiplo elevato (`> 50×` P/E trailing), assorbimento di capitale circolante (scorte salite oltre `$3.2B` con flessione sequenziale del FCF Q3 e impegni pluriennali su memorie), concentrazione su grandi cloud provider e vendite 10b5-1 di executive (COO). Livelli: supporto immediato EMA9 `$224.98` e VAH `$220.65` (zona critica di tenuta per conferma volumi a gennaio).

### 10. **SHOP** — Score `72` (`[30, 24, 0, 14, 4]`) · Record Holiday GMV & AI Agentic Checkout
* **Struttura prezzo/volumi:** Uptrend consolidato (`1Y $117.76 → 1M $166.64`, `+5.7 ATR`), `RS 1M +23.9pp` / `3M +23.2pp`, breakout VAH (`$173.22`) con `RSI 65.7` e segnale `Test EMA 9/21` (`EMA9 $172.73`). **Attenzione ai volumi:** registra l'`RVOL 1D` più basso della Top 12 (**`0.28×`**, 3D `0.64×`).
* **Catalizzatore & validità volumi:** Il rally di dicembre è stato alimentato dal **Black Friday–Cyber Monday record** (**`$18.1B` GMV** in 4 giorni, `+24%` YoY, picco `$6.8M/min`, `> 94M` acquirenti), a seguito di un Q3 robusto (`$3.74B` ricavi `+31.6%` YoY; Merchant Solutions `+35.5%`; penetrazione Shopify Payments `> 68%`; FCF margin `22%`). Guidance Q4: ricavi *"low-thirties %"* e FCF margin `~19%`. Tema emergente: adozione di Shop Pay come checkout nativo per l'**AI agentic commerce** (es. espansione agenti AI Meta in UE).
* **Rischi & livelli operativi:** Liquidità della seduta estremamente sottile (`0.28×`), valutazione ricca dopo il recupero dai minimi (`~$94`) e aumento spese operative AI/marketing che frena l'espansione sequenziale dei margini. Earnings Q4 attesi tra il **10 e il 17 febbraio 2027**. Attendere conferma volumetrica sopra `$177–$180` o difesa dell'area `$172.70–$173.20` (EMA9 / VAH).

---

## 4. Sintesi Rapida #11–#12 & Watchlist Operativa

* **#11 META (`sc=72`, `$722.07`, `RVOL 0.61×`, `RSI 63.0`):** Breakout VAH (`$700.77`) e tenuta EMA9 (`$714.82`) sostenuti da Core Ads Q3 (`$64.6B`, `+26%` YoY, prezzi medi adv `+14%`), Advantage+ e rollout dei modelli AI *Muse*. **Rischio chiave:** Capex FY2026 confermato a `$135B–$145B` (FCF Q3 negativo `-$2.12B`), spese 2027 stimate fino a `~$229B` e contenziosi regolatori USA/UE.
* **#12 GE (`sc=72`, `$354.47`, `RVOL 0.60×`, `RSI 59.5`):** `REVERSAL_UP` + breakout VAH (`$348.26`) con backlog servizi commerciali `> $170B`, ordini Q3 `+49%` (`$19B`), guidance FY26 alzata (EPS `$8.00–$8.10`, FCF `$9.1B–$9.4B`) e ritorno del `100%` del FCF (`$4B` buyback Q3). **Rischio emerso a fine dicembre:** fallimento del test di validazione della modifica *mid-seal* sul motore **GE9X** (777X) + `$300M` di costi aggiuntivi stimati nel 2027, che ha innescato il downgrade di DZ Bank a *Sell* (`$295`). Earnings Q4 il **21 gennaio 2027**.

### Calendario Catalizzatori Imminenti & Priorità di Esecuzione

| Data | Titolo | Evento / Catalizzatore | Focus Operativo |
|---|---|---|---|
| **2027-01-01** | **APH** | Avvio buyback triennale da **`$4B`** | Monitorare breakout cluster `$79.20–$80.21` con ritorno volumi |
| **2027-01-04** | **IONQ** | Ingresso effettivo **S&P MidCap 400** (pre-market) | Gestire volatilità (`ATR% 8.47%`) e rischio *sell-the-news* su `$34.45` |
| **2027-01-21** | **GE** | Earnings Q4 / FY2026 + outlook 2027 | Verificare aggiornamento costi/timeline GE9X su supporto `$348.26` |
| **2027-01-27** | **APH** | Earnings Q4 2026 (pre-market) | Conferma book-to-bill AI datacom e margini post-acquisizioni |
| **2027-01-29** | **BEP** | Earnings Q4 / FY2026 | Normalizzazione volumi post-fusione `BEP`/`BEPC` e FFO FY |
| **2027-02-04** | **TPR** | Earnings Q2 FY2027 (holiday, pre-market) | Verifica momentum Coach, impatto dazi e tenuta area `$130` |

#### Priorità Operative a Brevissimo

* **Setup più pronti con volumi/compressione puliti:** `TPR` (unico breakout con `RVOL 1D/3D > 1.1×`), `APH` e `SNOW` (cluster multi-livello stretti da attivare al ritorno dei volumi di gennaio).
* **Setup event-driven da gestire tatticamente:** `IONQ` (flusso indice 4 gennaio, volatilità elevata) e `BEP` (ottima struttura ma attendere normalizzazione volumi post-unificazione su retest `$35.50–$36.55`).
* **Leader da attendere su pullback/conferma volumi:** `CSCO` (`RSI 76.2`), `PANW` (`RSI 73.3`), `ANET` (`RSI 67.7`) e `SHOP` (`RVOL 0.28×`).

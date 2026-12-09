# Patched values — grouped by class / function / stage

Every constant changed for the 60→120 Hz port. Generated from `scripts/dexpatch.py` tables + `scripts/smali_stage.py`.

## How patterns map to stages

- 31 enemy-pattern classes are registered in `be.<clinit>` in fixed order (below). Stage code `i = stage*1000 + n`; `be` selects by `i%1000-1`; the GUI builds `i` in `menu.StageSelectActivity`, stage = `i/1000`. **A `b/XX` class is reused across the stages that select it**, so per-class patches affect all those stages. `ad/ab/ae/o/k/m/p/avatar/*/menu/*/v` are **core/shared** (affect every stage).

## CORE / SHARED (affect every stage)

### ab  (4 values)
| table | offset | function | old→new |
|---|---|---|---|
| T6 | 0x02B520 | ab.d = 20, ab.f = 20 | 20→40 |
| T6 | 0x02B528 | ab.e = 10 | 10→20 |
| T6 | 0x02B568 | ab.d = 20, ab.f = 20 | 20→40 |
| T6 | 0x02B570 | ab.e = 10 | 10→20 |

### ad  (4 values)
| table | offset | function | old→new |
|---|---|---|---|
| T5 | 0x02BD0C | ad.i / 60.0 | 60.0→120.0 |
| T5 | 0x02BD48 | ad.i / 60.0 | 60.0→120.0 |
| T6 | 0x02BD84 | ad.a * 170 / 40 | 40→80 |
| T6 | 0x02C61E | flash ends at ad.a == 40 | 40→80 |

### ae  (2 values)
| table | offset | function | old→new |
|---|---|---|---|
| T5 | 0x02D326 | ae.i / 60.0 | 60.0→120.0 |
| T5 | 0x02D362 | ae.i / 60.0 | 60.0→120.0 |

### avatar/Gekkou  (1 values)
| table | offset | function | old→new |
|---|---|---|---|
| T7 | 0x031ACA | %2->%4 | %2→%4 |

### avatar/Reimu  (1 values)
| table | offset | function | old→new |
|---|---|---|---|
| T7 | 0x032D62 | %2->%4 | %2→%4 |

### avatar/Shinden  (3 values)
| table | offset | function | old→new |
|---|---|---|---|
| T7 | 0x0331A4 | %3->%6 | %3→%6 |
| T7 | 0x0332FA | %3->%6 | %3→%6 |
| T7 | 0x033312 | %3->%6 | %3→%6 |

### avatar/SpaceShip  (2 values)
| table | offset | function | old→new |
|---|---|---|---|
| T7 | 0x0336B4 | %4->%8 | %4→%8 |
| T7 | 0x03381C | %2->%4 | %2→%4 |

### avatar/VicViper  (2 values)
| table | offset | function | old→new |
|---|---|---|---|
| T7 | 0x0349D4 | %4->%8 | %4→%8 |
| T7 | 0x034A7A | %2->%4 | %2→%4 |

### b/a  (1 values)
| table | offset | function | old→new |
|---|---|---|---|
| T5 | 0x03658E | (ad.a - 50) / 60.0 | 60.0→120.0 |

### firstaniv/a  (4 values)
| table | offset | function | old→new |
|---|---|---|---|
| T7 | 0x05E622 | %7->%14 | %7→%14 |
| T7 | 0x05EA48 | %30->%60 | %30→%60 |
| T7 | 0x05EAEA | %2->%4 | %2→%4 |
| T7 | 0x05F2FA | %5->%10 | %5→%10 |

### firstaniv/c  (2 values)
| table | offset | function | old→new |
|---|---|---|---|
| T5 | 0x05FF8E | firstaniv/c.i / 60.0 | 60.0→120.0 |
| T5 | 0x05FFCA | firstaniv/c.i / 60.0 | 60.0→120.0 |

### j.c  (4 values)
| table | offset | function | old→new |
|---|---|---|---|
| T5 | 0x063C1A | j.c.i / 60.0 | 60.0→120.0 |
| T5 | 0x063C56 | j.c.i / 60.0 | 60.0→120.0 |
| T6 | 0x063C92 | j.c.a * 170 / 40 | 40→80 |
| T6 | 0x0643E0 | flash ends at j.c.a == 40 | 40→80 |

### j/a/b  (2 values)
| table | offset | function | old→new |
|---|---|---|---|
| T7 | 0x062F78 | %40->%80 | %40→%80 |
| T7 | 0x062FB8 | %2->%4 | %2→%4 |

### m  (3 values)
| table | offset | function | old→new |
|---|---|---|---|
| T7 | 0x065C2C | %6->%12 | %6→%12 |
| T7 | 0x065CA6 | %4->%8 | %4→%8 |
| T7 | 0x065CFA | %6->%12 | %6→%12 |

### o  (22 values)
| table | offset | function | old→new |
|---|---|---|---|
| T7 | 0x06D452 | alpha -= 0.035/tick | ÷2 |
| T7 | 0x06D462 | .q countdown @447586 | ÷2 |
| T7 | 0x06D66C | alpha -= 0.035/tick | ÷2 |
| T7 | 0x06D67C | .q countdown @448124 | ÷2 |
| T7 | 0x06D7D8 | alpha -= 0.035/tick | ÷2 |
| T7 | 0x06D7E8 | .q countdown @448488 | ÷2 |
| T7 | 0x06D812 | alpha -= 0.035/tick | ÷2 |
| T7 | 0x06D944 | .q countdown @448836 | ÷2 |
| T7 | 0x06DA88 | .q countdown @449160 | ÷2 |
| T7 | 0x06DBA6 | .q countdown @449446 | ÷2 |
| T7 | 0x06DD82 | .q countdown @449922 | ÷2 |
| T7 | 0x06DE84 | .q countdown @450180 | ÷2 |
| T7 | 0x06DFFC | .q countdown @450556 | ÷2 |
| T7 | 0x06E032 | .q countdown @450610 | ÷2 |
| T7 | 0x06E14A | .q countdown @450890 | ÷2 |
| T7 | 0x06E22E | .q countdown @451118 | ÷2 |
| T7 | 0x06E322 | .q countdown @451362 | ÷2 |
| T7 | 0x06E402 | .q countdown @451586 | ÷2 |
| T7 | 0x06E458 | .q countdown @451672 | ÷2 |
| T7 | 0x06E682 | .q countdown @452226 | ÷2 |
| T7 | 0x06E722 | .q countdown @452386 | ÷2 |
| T7 | 0x06EFDE | %16->%32 | %16→%32 |

## PATTERN classes (b/XX, registry order; affect the stages that select them)

### b/n  [registry #1]  (30 values)
| table | offset | function | old→new |
|---|---|---|---|
| smali | 0x00001A | d()V iput v5, p0, Ljakiganicsystems/danmakudeath/b/n;->u:I → const/16 v0, 0x64
    iput v0, p0, Ljakiganicsystems/danmakudeath/b/n;->u:I | edit |
| smali | 0x00001B | d()V const/16 v0, 0xb4 → const/16 v0, 0x168 | edit |
| smali | 0x00002C | d()V const/16 v0, 0x2d → const/16 v0, 0x5a | edit |
| smali | 0x00002E | d()V const/16 v0, 0xaa → const/16 v0, 0x154 | edit |
| smali | 0x000037 | d()V const/16 v0, 0x23 → const/16 v0, 0x46 | edit |
| smali | 0x000039 | d()V const/16 v0, 0x91 → const/16 v0, 0x122 | edit |
| smali | 0x000045 | d()V const/16 v0, 0x1e → const/16 v0, 0x3c | edit |
| smali | 0x000047 | d()V const/16 v0, 0x82 → const/16 v0, 0x104 | edit |
| smali | 0x000052 | d()V const/16 v0, 0x1b → const/16 v0, 0x36 | edit |
| smali | 0x000054 | d()V const/16 v0, 0x78 → const/16 v0, 0xf0 | edit |
| smali | 0x000078 | f()V const/16 v1, 0x2b → const/16 v1, 0x56 | edit |
| smali | 0x00007F | f()V const/16 v1, 0x56 → const/16 v1, 0xac | edit |
| smali | 0x000084 | f()V const/16 v1, 0x12c → const/16 v1, 0x258 | edit |
| smali | 0x00008E | f()V const/16 v1, 0x5a → const/16 v1, 0xb4 | edit |
| smali | 0x000095 | f()V const/16 v1, 0x3c → const/16 v1, 0x78 | edit |
| smali | 0x0000BF | f()V const/16 v1, 0x58 → const/16 v1, 0xb0 | edit |
| smali | 0x0000D0 | f()V const/16 v1, 0x64 → const/16 v1, 0xc8 | edit |
| smali | 0x0000D7 | f()V const/16 v1, 0x78 → const/16 v1, 0xf0 | edit |
| smali | 0x0000EB | f()V const/16 v1, 0x14 → const/16 v1, 0x28 | edit |
| T7 | 0x04BBDC | .x/.z=3.5 (shared v3) | ÷2 |
| T7 | 0x04BC4C | .x=3.4 (br1) | ÷2 |
| T7 | 0x04BC56 | .z=1.0 (angular rate, br1) | ÷2 |
| T7 | 0x04BCA0 | .z=1.4 (angular rate, br2) | ÷2 |
| T7 | 0x04BCCC | .x=4.0 (br3) | ÷2 |
| T7 | 0x04BCD4 | .z=2.1 (angular rate, br3) | ÷2 |
| T7 | 0x04BD04 | .x=4.7 (br4) | ÷2 |
| T7 | 0x04BD0E | .z=2.8 (angular rate, br4) | ÷2 |
| T7 | 0x04BD3A | .x=5.2 (br5) | ÷2 |
| T7 | 0x04BDEA | p.d speed=3.0 (inline) | ÷2 |
| T7 | 0x04C06A | %8->%16 | %8→%16 |

### b/ab  [registry #2]  (15 values)
| table | offset | function | old→new |
|---|---|---|---|
| T7 | 0x0379BC | .s = 9.0   (shared reg v6) | ÷2 |
| T7 | 0x0379C0 | .x = 3.5   (shared reg v5) | ÷2 |
| T7 | 0x0379C4 | .v = 5.0   (shared reg v4) | ÷2 |
| T7 | 0x0379F0 | .s = 10.0 | ÷2 |
| T7 | 0x0379F8 | .t = 2.4   (speed) | ÷2 |
| T7 | 0x037A06 | .v = 6.5 | ÷2 |
| T7 | 0x037A14 | .x = 5.3 | ÷2 |
| T7 | 0x037A28 | .t = 2.6   (speed) | ÷2 |
| T7 | 0x037A40 | .x = 4.7 | ÷2 |
| T7 | 0x037A54 | .t = 3.0   (speed) | ÷2 |
| T7 | 0x037A72 | .s = 8.0 | ÷2 |
| T7 | 0x037A7A | .t = 3.8   (speed) | ÷2 |
| T7 | 0x037B7C | speed = 1.65 (reg v11) | ÷2 |
| T7 | 0x037C30 | speed = 2.0 | ÷2 |
| T7 | 0x037C5E | speed = 2.0 | ÷2 |

### b/h  [registry #4]  (13 values)
| table | offset | function | old→new |
|---|---|---|---|
| smali | 0x000159 | f rem-int/lit8 v0, v0, 0x50 → rem-int/lit16 v0, v0, 0xa0 | edit |
| smali | 0x000170 | f rem-int/lit8 v0, v0, 0x50 → rem-int/lit16 v0, v0, 0xa0 | edit |
| T7 | 0x043E14 | .y/.A=5.0 (shared v3, br3) | ÷2 |
| T7 | 0x043E18 | .x=1.7 (shared v2, br1-3) | ÷2 |
| T7 | 0x043E56 | .y=3.8 (br1) | ÷2 |
| T7 | 0x043E68 | .A=4.0 (br1) | ÷2 |
| T7 | 0x043E8E | .y=4.3 (br2) | ÷2 |
| T7 | 0x043E9C | .A=4.5 (br2) | ÷2 |
| T7 | 0x043EE4 | .x=3.5 (br4) | ÷2 |
| T7 | 0x043EEC | .y=7.0 (br4) | ÷2 |
| T7 | 0x043EFC | .A=6.5 (br4) | ÷2 |
| T7 | 0x04450A | %60->%120 | %60→%120 |
| T7 | 0x044540 | %60->%120 | %60→%120 |

### b/j  [registry #5]  (41 values)
| table | offset | function | old→new |
|---|---|---|---|
| smali | 0x000003 | d()V const/4 v3, 0x3 → const/16 v3, 0x6 | edit |
| smali | 0x000017 | d()V const/4 v0, 0x4 → const/16 v0, 0x8 | edit |
| smali | 0x00001D | d()V const/16 v0, 0x64 → const/16 v0, 0xc8 | edit |
| smali | 0x000020 | d()V const/4 v0, 0x7 → const/16 v0, 0xe | edit |
| smali | 0x000024 | d()V const/high16 v0, 0x40e00000    # 7.0f → const/high16 v0, 0x40600000    # 3.5f | edit |
| smali | 0x000026 | d()V const/16 v0, 0xc → const/16 v0, 0x18 | edit |
| smali | 0x00002F | d()V const/16 v0, 0x50 → const/16 v0, 0xa0 | edit |
| smali | 0x000033 | d()V const/4 v0, 0x5 → const/16 v0, 0xa | edit |
| smali | 0x000037 | d()V const/high16 v0, 0x40c00000    # 6.0f → const/high16 v0, 0x40400000    # 3.0f | edit |
| smali | 0x000039 | d()V const/16 v0, 0xa → const/16 v0, 0x14 | edit |
| smali | 0x00003B | f()V const/high16 v1, 0x40800000    # 4.0f → const/high16 v1, 0x40000000    # 2.0f | edit |
| smali | 0x00003C | d()V const/4 v0, 0x2 → const/16 v0, 0x4 | edit |
| smali | 0x00003E | f()V const/high16 v3, 0x3f800000    # 1.0f → const/high16 v3, 0x3f000000    # 0.5f | edit |
| smali | 0x000043 | d()V const/16 v0, 0x37 → const/16 v0, 0x6e | edit |
| smali | 0x000048 | d()V const/high16 v0, 0x40b00000    # 5.5f → const/high16 v0, 0x40300000    # 2.75f | edit |
| smali | 0x00004A | d()V const/16 v0, 0x8 → const/16 v0, 0x10 | edit |
| smali | 0x00004D | d()V const/4 v0, 0x2 → const/16 v0, 0x4 | edit |
| smali | 0x00004E | f()V const/16 v1, 0xa → const/16 v1, 0x14 | edit |
| smali | 0x000055 | d()V iput v2, p0, Ljakiganicsystems/danmakudeath/b/j;->D:I → const/16 v0, 0x32
    iput v0, p0, Ljakiganicsystems/danmakudeath/b/j;->D:I | edit |
| smali | 0x000059 | d()V const/high16 v0, 0x40b00000    # 5.5f → const/high16 v0, 0x40300000    # 2.75f | edit |
| smali | 0x00005B | d()V const/4 v0, 0x4 → const/16 v0, 0x8 | edit |
| smali | 0x00008D | f()V const/16 v1, 0x28 → const/16 v1, 0x50 | edit |
| smali | 0x0000D5 | f()V const/16 v1, 0x1cc → const/16 v1, 0x398 | edit |
| smali | 0x000129 | f()V const/16 v1, 0x6e → const/16 v1, 0xdc | edit |
| T7 | 0x045E28 | .E=4.3 (shared v6, br3-4) | ÷2 |
| T7 | 0x045E2E | .G=3.1 (shared v5, br3-4) | ÷2 |
| T7 | 0x045E34 | .B/.E=3.0 (shared v4) | ÷2 |
| T7 | 0x045EB2 | .G=2.4 (br1) | ÷2 |
| T7 | 0x045ED6 | .B=3.2 (br2) | ÷2 |
| T7 | 0x045EF0 | .E=3.7 (br2) | ÷2 |
| T7 | 0x045F00 | .G=2.7 (br2) | ÷2 |
| T7 | 0x045F26 | .B=3.5 (br3) | ÷2 |
| T7 | 0x045F6A | .B=4.0 (br4) | ÷2 |
| T7 | 0x0464BC | inline speed 3.0 | ÷2 |
| T7 | 0x0464D8 | inline speed 2.76 | ÷2 |
| T7 | 0x0464F6 | inline speed 2.52 | ÷2 |
| T7 | 0x046514 | inline speed 2.28 | ÷2 |
| T7 | 0x046532 | inline speed 2.04 | ÷2 |
| T7 | 0x046550 | inline speed 1.8 | ÷2 |
| T7 | 0x04656E | inline speed 1.56 | ÷2 |
| T7 | 0x04658C | inline speed 1.32 | ÷2 |

### b/o  [registry #8]  (1 values)
| table | offset | function | old→new |
|---|---|---|---|
| smali | 0x000022 | f rem-int/lit8 v0, v0, 0x50 → rem-int/lit16 v0, v0, 0xa0 | edit |

### b/w  [registry #9]  (11 values)
| table | offset | function | old→new |
|---|---|---|---|
| smali | 0x000000 | d const/4 v6, 0x2 → const/4 v6, 0x4 | edit |
| smali | 0x000001 | d const/16 v5, 0x8c → const/16 v5, 0x118 | edit |
| smali | 0x00001B | d const/16 v0, 0xc → const/16 v0, 0x18 | edit |
| smali | 0x00001F | d iput v4, p0, Ljakiganicsystems/danmakudeath/b/w;->F:I → const/16 v0, 0x8
    iput v0, p0, Ljakiganicsystems/danmakudeath/b/w;->F:I | edit |
| smali | 0x000026 | d const/16 v0, 0xa → const/16 v0, 0x14 | edit |
| smali | 0x00002A | d iput v2, p0, Ljakiganicsystems/danmakudeath/b/w;->F:I → const/16 v0, 0x6
    iput v0, p0, Ljakiganicsystems/danmakudeath/b/w;->F:I | edit |
| smali | 0x000034 | d const/4 v0, 0x7 → const/16 v0, 0xe | edit |
| smali | 0x00003A | d const/16 v0, 0x64 → const/16 v0, 0xc8 | edit |
| smali | 0x00003E | d iput v4, p0, Ljakiganicsystems/danmakudeath/b/w;->B:I → const/16 v0, 0x8
    iput v0, p0, Ljakiganicsystems/danmakudeath/b/w;->B:I | edit |
| smali | 0x00004F | g rem-int/lit16 v0, v0, 0x2bc → rem-int/lit16 v0, v0, 0x578 | edit |
| smali | 0x000050 | g const/16 v1, 0x15e → const/16 v1, 0x2bc | edit |

### b/af  [registry #11]  (8 values)
| table | offset | function | old→new |
|---|---|---|---|
| smali | 0x000000 | d const/16 v2, 0x8 → const/16 v2, 0x10 | edit |
| smali | 0x000009 | z rem-int/lit16 v0, v0, 0x1f4 → rem-int/lit16 v0, v0, 0x3e8 | edit |
| smali | 0x00000A | z const/16 v1, 0xdc → const/16 v1, 0x1b8 | edit |
| smali | 0x000019 | d const/4 v0, 0x7 → const/16 v0, 0xe | edit |
| smali | 0x00001B | d const/16 v0, 0xb → const/16 v0, 0x16 | edit |
| smali | 0x00002B | d const/16 v0, 0xa → const/16 v0, 0x14 | edit |
| smali | 0x000034 | d const/16 v0, 0xc → const/16 v0, 0x18 | edit |
| smali | 0x00003E | d const/16 v0, 0xe → const/16 v0, 0x1c | edit |

### b/q  [registry #12]  (13 values)
| table | offset | function | old→new |
|---|---|---|---|
| smali | 0x00000D | g rem-int/lit8 v0, v0, 0x7 → rem-int/lit8 v0, v0, 0xe | edit |
| smali | 0x00001E | d iput v3, p0, Ljakiganicsystems/danmakudeath/b/q;->E:I → const/16 v0, 0x6
    iput v0, p0, Ljakiganicsystems/danmakudeath/b/q;->E:I | edit |
| smali | 0x00001F | d iput v5, p0, Ljakiganicsystems/danmakudeath/b/q;->C:I → const/16 v0, 0x8
    iput v0, p0, Ljakiganicsystems/danmakudeath/b/q;->C:I | edit |
| smali | 0x000028 | d iput v2, p0, Ljakiganicsystems/danmakudeath/b/q;->E:I → const/16 v0, 0x4
    iput v0, p0, Ljakiganicsystems/danmakudeath/b/q;->E:I | edit |
| smali | 0x000029 | d iput v3, p0, Ljakiganicsystems/danmakudeath/b/q;->C:I → const/16 v0, 0x6
    iput v0, p0, Ljakiganicsystems/danmakudeath/b/q;->C:I | edit |
| smali | 0x000033 | d iput v2, p0, Ljakiganicsystems/danmakudeath/b/q;->C:I → const/16 v0, 0x4
    iput v0, p0, Ljakiganicsystems/danmakudeath/b/q;->C:I | edit |
| smali | 0x000041 | d iput v2, p0, Ljakiganicsystems/danmakudeath/b/q;->C:I → const/16 v0, 0x4
    iput v0, p0, Ljakiganicsystems/danmakudeath/b/q;->C:I | edit |
| T7 | 0x04DB70 | .r=0.4 (angular rate) | ÷2 |
| T7 | 0x04DB92 | .w=3.5 (speed) | ÷2 |
| T7 | 0x04DECC | .w=3.8 (speed) | ÷2 |
| T7 | 0x04E11A | p.a speed=9.0 (inline) | ÷2 |
| T7 | 0x04E210 | p.a speed=4.0 (inline) | ÷2 |
| T7 | 0x04E22A | p.a speed=5.4 (inline) | ÷2 |

### b/d  [registry #13]  (17 values)
| table | offset | function | old→new |
|---|---|---|---|
| T7 | 0x03FF30 | .q -= 1.0/tick (frame countdown) | ÷2 |
| T7 | 0x0401F8 | v3 = 4.0    (shared speed reg) | ÷2 |
| T7 | 0x04024E | .u = 3.1    (speed, branch 1) | ÷2 |
| T7 | 0x040284 | .A = 3.6    (speed, branch 1) | ÷2 |
| T7 | 0x0402EC | .u = 3.3    (speed, branch 2) | ÷2 |
| T7 | 0x04031C | .A = 3.8    (speed, branch 2) | ÷2 |
| T7 | 0x040326 | .C = 4.5    (speed, branch 2) | ÷2 |
| T7 | 0x040374 | .u = 3.5    (speed, branch 3) | ÷2 |
| T7 | 0x0403A4 | .C = 5.0    (speed, branch 3) | ÷2 |
| T7 | 0x040410 | .A = 4.5    (speed, branch 4) | ÷2 |
| T7 | 0x040418 | .C = 6.0    (speed, branch 4) | ÷2 |
| T7 | 0x04067C | speed = 4.0  (inline) | ÷2 |
| T7 | 0x040AB4 | ring p.a speed = 2.8 (arg5) | ÷2 |
| T7 | 0x040B1C | speed = 4.0  (inline) | ÷2 |
| T7 | 0x040B5A | speed = 4.0  (inline) | ÷2 |
| T7 | 0x040B9C | speed = 4.0  (inline) | ÷2 |
| T7 | 0x040BDE | p.e speed = 2.6 (arg4) | ÷2 |

### b/c  [registry #14]  (16 values)
| table | offset | function | old→new |
|---|---|---|---|
| smali | 0x00001D | d()V const/16 v0, 0x11 → const/16 v0, 0x22 | edit |
| smali | 0x00001F | <init>()V const/16 v0, 0xf → const/16 v0, 0x1e | edit |
| smali | 0x000020 | d()V const/16 v0, 0x21 → const/16 v0, 0x42 | edit |
| smali | 0x00002A | <init>()V const/16 v0, 0x19 → const/16 v0, 0x32 | edit |
| smali | 0x000032 | d()V const/16 v0, 0xc → const/16 v0, 0x18 | edit |
| smali | 0x000035 | d()V const/16 v0, 0x19 → const/16 v0, 0x32 | edit |
| smali | 0x000047 | d()V const/4 v0, 0x6 → const/16 v0, 0xc | edit |
| smali | 0x00004B | d()V const/16 v0, 0x16 → const/16 v0, 0x2c | edit |
| smali | 0x00005C | d()V const/4 v0, 0x5 → const/16 v0, 0xa | edit |
| smali | 0x000060 | d()V const/16 v0, 0x14 → const/16 v0, 0x28 | edit |
| T7 | 0x03F0E8 | %5->%10 | %5→%10 |
| T7 | 0x03F124 | %5->%10 | %5→%10 |
| T7 | 0x03F186 | %5->%10 | %5→%10 |
| T7 | 0x03F1EC | %5->%10 | %5→%10 |
| T7 | 0x03F23C | %5->%10 | %5→%10 |
| T7 | 0x03F28C | %5->%10 | %5→%10 |

### b/f  [registry #15]  (6 values)
| table | offset | function | old→new |
|---|---|---|---|
| smali | 0x000028 | h rem-int/lit8 v0, v0, 0x5a → rem-int/lit16 v0, v0, 0xb4 | edit |
| T7 | 0x04271C | %40->%80 | %40→%80 |
| T7 | 0x042A06 | %35->%70 | %35→%70 |
| T7 | 0x042BDC | %40->%80 | %40→%80 |
| T7 | 0x042F3C | %40->%80 | %40→%80 |
| T7 | 0x042FB2 | %2->%4 | %2→%4 |

### b/u  [registry #16]  (2 values)
| table | offset | function | old→new |
|---|---|---|---|
| T7 | 0x052944 | %5->%10 | %5→%10 |
| T7 | 0x052A30 | %7->%14 | %7→%14 |

### b/y  [registry #17]  (13 values)
| table | offset | function | old→new |
|---|---|---|---|
| T7 | 0x055BEA | .D=0.1 (per-tick osc step) | ÷2 |
| T7 | 0x055C9A | %4->%8 | %4→%8 |
| T7 | 0x055F40 | .w += 0.6 (angular rate) | ÷2 |
| T7 | 0x0562E6 | .E=4.0 (speed, br1) | ÷2 |
| T7 | 0x0562F8 | .H=3.4 (speed, br1) | ÷2 |
| T7 | 0x056316 | .E=4.2 (speed, br2) | ÷2 |
| T7 | 0x05632C | .H=3.6 (speed, br2) | ÷2 |
| T7 | 0x05634A | .E=4.5 (speed, br3) | ÷2 |
| T7 | 0x056360 | .H=3.85 (speed, br3) | ÷2 |
| T7 | 0x056380 | .E=5.3 (speed, br4) | ÷2 |
| T7 | 0x056392 | .H=4.3 (speed, br4) | ÷2 |
| T7 | 0x0564D6 | %16->%32 | %16→%32 |
| T7 | 0x056548 | .L += 13.5 (angular rate) | ÷2 |

### b/p  [registry #18]  (1 values)
| table | offset | function | old→new |
|---|---|---|---|
| T7 | 0x04D06A | %2->%4 | %2→%4 |

### b/ac  [registry #19]  (14 values)
| table | offset | function | old→new |
|---|---|---|---|
| T7 | 0x038034 | .L = 0.3    (oscillator rate) | ÷2 |
| T7 | 0x03832A | %8->%16 | %8→%16 |
| T7 | 0x0384F2 | .w = 2.3    (speed, branch 1) | ÷2 |
| T7 | 0x038504 | .y = 6.0    (speed, branch 1) | ÷2 |
| T7 | 0x03857A | .w = 2.7    (speed, branch 2) | ÷2 |
| T7 | 0x03858C | .y = 7.0    (speed, branch 2) | ÷2 |
| T7 | 0x0385AA | .w = 3.0    (speed, branch 3) | ÷2 |
| T7 | 0x0385B6 | .y = 9.0    (speed, branch 3) | ÷2 |
| T7 | 0x0385D4 | .w = 3.5    (speed, branch 4) | ÷2 |
| T7 | 0x0385E0 | .y = 11.0   (speed, branch 4) | ÷2 |
| T7 | 0x038796 | %15->%30 | %15→%30 |
| T7 | 0x038B2E | %25->%50 | %25→%50 |
| T7 | 0x038B3C | %50->%100 | %50→%100 |
| T7 | 0x038B84 | %7->%14 | %7→%14 |

### b/g  [registry #20]  (12 values)
| table | offset | function | old→new |
|---|---|---|---|
| smali | 0x000008 | g()V const/16 v1, 0xa → const/16 v1, 0x14 | edit |
| smali | 0x00000B | <init>()V const/16 v0, 0xc → const/16 v0, 0x18 | edit |
| smali | 0x00000F | <init>()V const/16 v0, 0x3c → const/16 v0, 0x78 | edit |
| smali | 0x000013 | g()V const/16 v1, 0x14 → const/16 v1, 0x28 | edit |
| smali | 0x000017 | d()V const/16 v0, 0x17 → const/16 v0, 0x2e | edit |
| smali | 0x00002E | d()V const/16 v0, 0x12 → const/16 v0, 0x24 | edit |
| smali | 0x000035 | d()V const/16 v0, 0xe → const/16 v0, 0x1c | edit |
| smali | 0x00003C | d()V const/16 v0, 0xb → const/16 v0, 0x16 | edit |
| smali | 0x00003F | d()V const/16 v0, 0x46 → const/16 v0, 0x8c | edit |
| smali | 0x000046 | d()V const/16 v0, 0x41 → const/16 v0, 0x82 | edit |
| smali | 0x00004C | d()V const/16 v0, 0x3c → const/16 v0, 0x78 | edit |
| smali | 0x000053 | d()V const/16 v0, 0x37 → const/16 v0, 0x6e | edit |

### b/t  [registry #21]  (5 values)
| table | offset | function | old→new |
|---|---|---|---|
| T7 | 0x05134A | %2->%4 | %2→%4 |
| T7 | 0x051366 | %8->%16 | %8→%16 |
| T7 | 0x0517E4 | %2->%4 | %2→%4 |
| T7 | 0x051808 | %2->%4 | %2→%4 |
| T7 | 0x051B2E | %15->%30 | %15→%30 |

### b/aa  [registry #22]  (1 values)
| table | offset | function | old→new |
|---|---|---|---|
| T7 | 0x0373F4 | %12->%24 | %12→%24 |

### b/z  [registry #23]  (16 values)
| table | offset | function | old→new |
|---|---|---|---|
| smali | 0x0000B1 | f rem-int/lit16 v0, v0, 0x96 → rem-int/lit16 v0, v0, 0x12c | edit |
| T7 | 0x056C94 | .P=1.1 (sweep rate, br1-3) | ÷2 |
| T7 | 0x05711A | ring p.a speed=7.0 (inline) | ÷2 |
| T7 | 0x05733C | .I/.J=0.9 (shared v4, br1) | ÷2 |
| T7 | 0x057342 | .M=0.8 (shared v3, br1-2) | ÷2 |
| T7 | 0x057348 | .I/.J=1.0 (shared v2, br2)+.M br3 | ÷2 |
| T7 | 0x057436 | .I=1.05 (br3) | ÷2 |
| T7 | 0x057440 | .J=1.1 (br3) | ÷2 |
| T7 | 0x057468 | .I=0.95 (br4) | ÷2 |
| T7 | 0x057472 | .J=1.2 (br4) | ÷2 |
| T7 | 0x05747C | .M=1.15 (br4) | ÷2 |
| T7 | 0x057496 | .P=1.8 (sweep rate, br4) | ÷2 |
| T7 | 0x057630 | %150->%300 | %150→%300 |
| T7 | 0x05765C | %45->%90 | %45→%90 |
| T7 | 0x05794E | %2->%4 | %2→%4 |
| T7 | 0x057C36 | ramp base +50 -> +25 (halve) | ÷2 |

### b/m  [registry #24]  (20 values)
| table | offset | function | old→new |
|---|---|---|---|
| smali | 0x000017 | d()V const/16 v0, 0x8 → const/16 v0, 0x10 | edit |
| smali | 0x000019 | d()V const/16 v0, 0x13 → const/16 v0, 0x26 | edit |
| smali | 0x000020 | <init>()V const/4 v0, 0x6 → const/16 v0, 0xc | edit |
| smali | 0x000022 | <init>()V const/16 v0, 0xe → const/16 v0, 0x1c | edit |
| smali | 0x000036 | d()V const/4 v0, 0x7 → const/16 v0, 0xe | edit |
| smali | 0x000038 | d()V const/16 v0, 0x11 → const/16 v0, 0x22 | edit |
| smali | 0x000053 | d()V const/4 v0, 0x6 → const/16 v0, 0xc | edit |
| smali | 0x000055 | d()V const/16 v0, 0xe → const/16 v0, 0x1c | edit |
| smali | 0x000073 | d()V const/4 v0, 0x5 → const/16 v0, 0xa | edit |
| smali | 0x000075 | d()V const/16 v0, 0x9 → const/16 v0, 0x12 | edit |
| T7 | 0x04AB94 | .F=4.4 (shared v6) | ÷2 |
| T7 | 0x04AB9A | .C=3.5 (shared v5) | ÷2 |
| T7 | 0x04AC1C | .C=2.1 (speed→.C getter) | ÷2 |
| T7 | 0x04AC32 | .F=3.0 (speed→.F getter) | ÷2 |
| T7 | 0x04AC98 | .C=2.7 | ÷2 |
| T7 | 0x04ACAE | .F=3.6 | ÷2 |
| T7 | 0x04AD16 | .C=3.3 | ÷2 |
| T7 | 0x04AD2C | .F=4.2 | ÷2 |
| T7 | 0x04B456 | %6->%12 | %6→%12 |
| T7 | 0x04B50E | %2->%4 | %2→%4 |

### b/k  [registry #25]  (21 values)
| table | offset | function | old→new |
|---|---|---|---|
| T7 | 0x046BEA | %9->%18 | %9→%18 |
| T7 | 0x046C14 | %10->%20 | %10→%20 |
| T7 | 0x047058 | %12->%24 | %12→%24 |
| T7 | 0x0470D4 | %2->%4 | %2→%4 |
| T7 | 0x0470F8 | %10->%20 | %10→%20 |
| T7 | 0x047104 | %10->%20 | %10→%20 |
| T7 | 0x047110 | %10->%20 | %10→%20 |
| T7 | 0x04711C | %10->%20 | %10→%20 |
| T7 | 0x047128 | %10->%20 | %10→%20 |
| T7 | 0x047134 | %10->%20 | %10→%20 |
| T7 | 0x047170 | %10->%20 | %10→%20 |
| T7 | 0x04717C | %10->%20 | %10→%20 |
| T7 | 0x047188 | %10->%20 | %10→%20 |
| T7 | 0x047194 | %10->%20 | %10→%20 |
| T7 | 0x0471A0 | %10->%20 | %10→%20 |
| T7 | 0x0471CA | %10->%20 | %10→%20 |
| T7 | 0x0471D6 | %10->%20 | %10→%20 |
| T7 | 0x0471E2 | %10->%20 | %10→%20 |
| T7 | 0x0471EE | %10->%20 | %10→%20 |
| T7 | 0x0472D0 | %7->%14 | %7→%14 |
| T7 | 0x0477C4 | %2->%4 | %2→%4 |

### b/v  [registry #26]  (42 values)
| table | offset | function | old→new |
|---|---|---|---|
| smali | 0x000000 | d()V const/4 v6, 0x3 → const/16 v6, 0x6 | edit |
| smali | 0x00001C | d()V const v0, 0x40266666    # 2.6f → const v0, 0x3fa66666    # 1.3f | edit |
| smali | 0x000022 | d()V const v0, 0x3f8f5c29    # 1.12f → const v0, 0x3f877664    # 1.0583f | edit |
| smali | 0x000024 | d()V const/4 v0, 0x6 → const/16 v0, 0xc | edit |
| smali | 0x000027 | d()V const/4 v0, 0x7 → const/16 v0, 0xe | edit |
| smali | 0x00003E | g()V const v1, 0x3ecccccd    # 0.4f → const v1, 0x3e4ccccd    # 0.2f | edit |
| smali | 0x000041 | d()V const v0, 0x402ccccd    # 2.7f → const v0, 0x3faccccd    # 1.35f | edit |
| smali | 0x000047 | d()V const v0, 0x3f8f5c29    # 1.12f → const v0, 0x3f877664    # 1.0583f | edit |
| smali | 0x000049 | d()V const/4 v0, 0x5 → const/16 v0, 0xa | edit |
| smali | 0x00004C | d()V const/4 v0, 0x7 → const/16 v0, 0xe | edit |
| smali | 0x000054 | d()V const v0, 0x402ccccd    # 2.7f → const v0, 0x3faccccd    # 1.35f | edit |
| smali | 0x00005A | d()V const v0, 0x3f8f5c29    # 1.12f → const v0, 0x3f877664    # 1.0583f | edit |
| smali | 0x00005C | d()V const/4 v0, 0x5 → const/16 v0, 0xa | edit |
| smali | 0x00005F | d()V const/4 v0, 0x6 → const/16 v0, 0xc | edit |
| smali | 0x00006B | d()V const v0, 0x40333333    # 2.8f → const v0, 0x3fb33333    # 1.4f | edit |
| smali | 0x00006E | f()V const/16 v1, 0x32 → const/16 v1, 0x64 | edit |
| smali | 0x000071 | d()V const v0, 0x3f91eb85    # 1.14f → const v0, 0x3f88aaa6    # 1.06771f | edit |
| smali | 0x000073 | d()V const/4 v0, 0x5 → const/16 v0, 0xa | edit |
| smali | 0x000076 | d()V const/4 v0, 0x7 → const/16 v0, 0xe | edit |
| smali | 0x000083 | d()V const/16 v0, 0x9 → const/16 v0, 0x12 | edit |
| smali | 0x000094 | d()V const v0, 0x3f8ccccd    # 1.1f → const v0, 0x3f863f5e    # 1.04881f | edit |
| smali | 0x0000AC | f()V const/16 v1, 0x23 → const/16 v1, 0x46 | edit |
| smali | 0x0000AD | d()V const/16 v0, 0xa → const/16 v0, 0x14 | edit |
| smali | 0x0000BF | d()V const v0, 0x3f8ccccd    # 1.1f → const v0, 0x3f863f5e    # 1.04881f | edit |
| smali | 0x0000C8 | d()V const/16 v0, 0xb → const/16 v0, 0x16 | edit |
| smali | 0x0000DA | d()V const v0, 0x3f8ccccd    # 1.1f → const v0, 0x3f863f5e    # 1.04881f | edit |
| smali | 0x0000DC | f()V const/16 v1, 0x1e → const/16 v1, 0x3c | edit |
| smali | 0x0000E3 | d()V const/16 v0, 0xc → const/16 v0, 0x18 | edit |
| smali | 0x0000F5 | d()V const v0, 0x3f8ccccd    # 1.1f → const v0, 0x3f863f5e    # 1.04881f | edit |
| smali | 0x000104 | d()V const v0, 0x3f970a3d    # 1.18f → const v0, 0x3f8b0b29    # 1.08628f | edit |
| smali | 0x000106 | d()V const/4 v0, 0x4 → const/16 v0, 0x8 | edit |
| smali | 0x000109 | d()V const/4 v0, 0x7 → const/16 v0, 0xe | edit |
| smali | 0x00010B | d()V const/16 v0, 0x3c → const/16 v0, 0x78 | edit |
| smali | 0x000118 | d()V const v0, 0x3f9851ec    # 1.19f → const v0, 0x3f8ba1ab    # 1.09087f | edit |
| smali | 0x00011A | d()V const/4 v0, 0x4 → const/16 v0, 0x8 | edit |
| smali | 0x00011D | d()V const/16 v0, 0x8 → const/16 v0, 0x10 | edit |
| smali | 0x00011F | d()V const/16 v0, 0x32 → const/16 v0, 0x64 | edit |
| smali | 0x00012D | d()V const v0, 0x3f9ae148    # 1.21f → const v0, 0x3f8ccccd    # 1.1f | edit |
| smali | 0x00012F | d()V const/4 v0, 0x4 → const/16 v0, 0x8 | edit |
| smali | 0x000132 | d()V const/16 v0, 0x8 → const/16 v0, 0x10 | edit |
| smali | 0x000140 | d()V const v0, 0x3f947ae1    # 1.16f → const v0, 0x3f89dc37    # 1.07703f | edit |
| smali | 0x000144 | d()V const/16 v0, 0xa → const/16 v0, 0x14 | edit |

### b/ae  [registry #27]  (11 values)
| table | offset | function | old→new |
|---|---|---|---|
| smali | 0x00001E | <init>()V const/16 v0, 0x46 → const/16 v0, 0x8c | edit |
| smali | 0x00002A | <init>()V const/16 v0, 0x3c → const/16 v0, 0x78 | edit |
| smali | 0x00005C | d()V const/16 v0, 0x78 → const/16 v0, 0xf0 | edit |
| smali | 0x000061 | g()V add-int/lit8 v1, v1, -0x28 → add-int/lit8 v1, v1, -0x50 | edit |
| smali | 0x000076 | d()V const/16 v0, 0x46 → const/16 v0, 0x8c | edit |
| smali | 0x00007F | d()V const/16 v0, 0x2f → const/16 v0, 0x5e | edit |
| smali | 0x000087 | d()V const/16 v0, 0x25 → const/16 v0, 0x4a | edit |
| smali | 0x000098 | d()V const/16 v0, 0x64 → const/16 v0, 0xc8 | edit |
| smali | 0x0000A4 | d()V const/16 v0, 0x5f → const/16 v0, 0xbe | edit |
| smali | 0x0000B0 | d()V const/16 v0, 0x55 → const/16 v0, 0xaa | edit |
| smali | 0x0000BB | d()V const/16 v0, 0x4a → const/16 v0, 0x94 | edit |

### b/i  [registry #28]  (5 values)
| table | offset | function | old→new |
|---|---|---|---|
| smali | 0x000014 | <init>()V const/16 v0, 0x28 → const/16 v0, 0x50 | edit |
| smali | 0x00001C | d()V const/16 v0, 0xc → const/16 v0, 0x18 | edit |
| smali | 0x000037 | d()V const/16 v0, 0x14 → const/16 v0, 0x28 | edit |
| smali | 0x000041 | d()V const/16 v0, 0x19 → const/16 v0, 0x32 | edit |
| smali | 0x00004A | d()V const/16 v0, 0x28 → const/16 v0, 0x50 | edit |

### b/s$a  [sub-pattern]  (9 values)
| table | offset | function | old→new |
|---|---|---|---|
| T7 | 0x04F814 | speed scale 0.5 | ÷2 |
| T7 | 0x04F842 | p.b speed 0.7 | ÷2 |
| T7 | 0x04FBDE | speed scale 0.75 | ÷2 |
| T7 | 0x04FBF8 | speed scale 1.0 | ÷2 |
| T7 | 0x04FC02 | speed scale 1.2 | ÷2 |
| T7 | 0x04FF44 | .f += 0.03 (alpha rate) | ÷2 |
| T7 | 0x04FF84 | .j += 5.0 (rate) | ÷2 |
| T7 | 0x04FFC4 | p.b speed 2.0 | ÷2 |
| T7 | 0x05005E | p.b speed 4.0 | ÷2 |

### b/i$a  [sub-pattern]  (3 values)
| table | offset | function | old→new |
|---|---|---|---|
| smali | 0x000058 | a()V rem-int/lit8 v0, v0, 0x50 → rem-int/lit16 v0, v0, 0xa0 | edit |
| T7 | 0x0449B8 | %6->%12 | %6→%12 |
| T7 | 0x044B00 | %4->%8 | %4→%8 |

### b/m$c  [sub-pattern]  (3 values)
| table | offset | function | old→new |
|---|---|---|---|
| T7 | 0x048D9C | %4->%8 | %4→%8 |
| T7 | 0x049294 | %2->%4 | %2→%4 |
| T7 | 0x0496C4 | %2->%4 | %2→%4 |

### b/r$a  [sub-pattern]  (1 values)
| table | offset | function | old→new |
|---|---|---|---|
| T7 | 0x04E890 | %3->%6 | %3→%6 |

### b/q$a  [sub-pattern]  (1 values)
| table | offset | function | old→new |
|---|---|---|---|
| smali | 0x000030 | a rem-int/lit8 v0, v0, 0x7 → rem-int/lit8 v0, v0, 0xe | edit |

## Registry patterns with NO rescale yet (still 2× — the remaining work)

Registry order: #1 b/n, #2 b/ab, #3 b/x, #4 b/h, #5 b/j, #6 b/ad, #7 b/e, #8 b/o, #9 b/w, #10 b/l, #11 b/af, #12 b/q, #13 b/d, #14 b/c, #15 b/f, #16 b/u, #17 b/y, #18 b/p, #19 b/ac, #20 b/g, #21 b/t, #22 b/aa, #23 b/z, #24 b/m, #25 b/k, #26 b/v, #27 b/ae, #28 b/i, #29 b/b, #30 b/s, #31 b/r

Un-rescaled: b/x, b/ad, b/e, b/l, b/b, b/s, b/r
; LIVE IN: the stereo audio-input ring in place of the main output.
;
; murdenihcam's RAM machines record the main output (MDS import symbols 4 and
; 5). The LIV machines record the external inputs instead (symbols 2 and 3),
; so they process what comes into IN A / IN B live, and never hear the main
; mix: no other track, and not themselves.
;
; MDS 1.1, "External audio input": symbol 2 is the first word of a read-only
; 256-word X ring, one pair a sample (input A, then input B); symbol 3 is an
; X word holding the position in that ring. INIT keeps the position; every
; RENDER reads 32 pairs from 96 words behind the kept position and then
; moves it on 64 words. Both wrap inside the ring (M = $FF).
;
; IN_SRC, set before this file by the build: 0 input A, 1 input B,
; 2 (A + B) / 2, as the RAM machines mix L and R.
;
; Track X memory (the RAM machines leave it all free):
;   X:(r6+IN_POS)  the kept ring offset, 0..255
;   X:(r6+IN_BLK)  this block's first pair, as a ring offset, 0..255
;
; Use:
;   INIT    include 'in_init.inc'    after "movec #>$ffffff,m6"
;   RENDER  include 'in_step.inc'    first, before ram_ring.inc, so the kept
;                                    position moves on every block, whatever
;                                    path RENDER takes (clearing, no slot, HOLD)
;           include 'in_block.inc'   where the main-output block was found:
;                                    leaves A1 = this block's first pair
;           movec #>$ff,m5           around the read loop (r5 walks the ring)
;           IN_MONO                  in the read loop: A = one mono sample,
;                                    r5 two words on (uses X0 for A + B)
;           movec #>$ffffff,m5       after the loop
;
; The JSON imports IN_POS_INIT (abi 3), IN_RING_INIT (abi 2), IN_RING (abi 2),
; and declares "x_workset_words": 2.

IN_POS  equ 0
IN_BLK  equ 1
IN_LAG  equ 96                  ; words behind the kept position (spec)
IN_STEP equ 64                  ; words a block: 32 pairs

IN_MONO macro
        if      IN_SRC==0
        move    x:(r5)+,a       ; input A
        move    (r5)+           ; (skip B)
        else
        if      IN_SRC==1
        move    (r5)+           ; (skip A)
        move    x:(r5)+,a       ; input B
        else
        move    x:(r5)+,a       ; (A + B) / 2
        move    x:(r5)+,x0
        add     x0,a
        asr     a
        endif
        endif
        endm

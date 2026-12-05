; LIVE IN, INIT: keep where the input ring is now (see in_ring.inc).
; Uses A and X0; keeps R1 (the track number).
IN_POS_INIT:
        move    x:>$000000,a    ; kind 1 / symbol 3: the input position word
IN_RING_INIT:
        move    #>$000000,x0    ; kind 1 / symbol 2: the input ring's first word
        sub     x0,a            ; as an offset in the ring
        and     #>$ff,a
        move    a1,x:(r6+IN_POS)
        clr     a
        move    a,x:(r6+IN_BLK)

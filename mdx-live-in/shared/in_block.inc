; LIVE IN: A1 = the address of this block's first input pair (input A; input B
; is the next word). The 32 pairs may wrap round the ring's end, so whoever
; walks them sets the pointer's M to $FF first (in_ring.inc). Uses A and X0.
        move    x:(r6+IN_BLK),a
IN_RING:
        move    #>$000000,x0    ; kind 1 / symbol 2: the input ring's first word
        add     x0,a

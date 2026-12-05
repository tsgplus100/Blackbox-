; LIVE IN, start of RENDER: this block's first pair is IN_LAG words behind the
; kept position; the kept position moves on IN_STEP words. Done on every
; block, before anything can return early, so the machine stays in step with
; the input even while its RAM slot is being cleared or is missing.
; Uses A and X0. Needs M6 linear.
        move    x:(r6+IN_POS),a
        move    #>IN_LAG,x0
        sub     x0,a
        and     #>$ff,a
        move    a1,x:(r6+IN_BLK)
        move    x:(r6+IN_POS),a
        move    #>IN_STEP,x0
        add     x0,a
        and     #>$ff,a
        move    a1,x:(r6+IN_POS)

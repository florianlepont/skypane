# SPDX-License-Identifier: AGPL-3.0-only
"""The two drawings of the wizard's "Which planes?" cards: a street map with
the circle around the frame, and a runway under the sky. Fixed markup,
decorative only (aria-hidden)."""

NEAR = (
    '<svg viewBox="0 0 340 170" class="wizard-choice__art" width="340" height="170" preserveAsp'
    'ectRatio="xMidYMid slice" style="display: block" aria-hidden="true"> <rect width="340" hei'
    'ght="170" fill="#EEF2F6"/> <path d="M-10 132 C 60 112, 110 150, 180 128 S 300 96, 350 112"'
    ' fill="none" stroke="#C7DCEF" stroke-width="12"/> <rect x="232" y="16" width="70" height="'
    '44" rx="10" fill="#DCEADB"/> <rect x="30" y="20" width="46" height="34" rx="8" fill="#DCEA'
    'DB"/> <g stroke="#fff" stroke-width="7" stroke-linecap="round" fill="none"><path d="M0 76 '
    'L340 70"/><path d="M118 -5 L128 175"/><path d="M214 -5 L206 175"/><path d="M0 22 L100 30"/'
    '><path d="M250 92 L340 150"/></g> <g stroke="#fff" stroke-width="3.5" stroke-linecap="roun'
    'd" fill="none"><path d="M128 40 L214 36"/><path d="M128 108 L210 104"/><path d="M40 76 L44'
    ' 170"/><path d="M290 70 L296 10"/></g> <circle cx="170" cy="74" r="58" fill="#1F2430" fill'
    '-opacity=".07" stroke="#1F2430" stroke-opacity=".45" stroke-width="1.6" stroke-dasharray="'
    '4 5"/> <circle cx="170" cy="74" r="30" fill="#1F2430" fill-opacity=".05"/> <path d="M96 22'
    ' L232 120" fill="none" stroke="#1F2430" stroke-opacity=".5" stroke-width="1.8" stroke-dash'
    'array="1 6" stroke-linecap="round"/> <polygon transform="translate(238 124) rotate(126)" p'
    'oints="0.0,-16.3 1.7,-14.3 1.7,-4.1 15.6,3.4 15.6,6.1 1.7,2.0 1.4,10.2 5.4,13.6 5.4,15.6 0'
    '.0,14.3 -5.4,15.6 -5.4,13.6 -1.4,10.2 -1.7,2.0 -15.6,6.1 -15.6,3.4 -1.7,-4.1 -1.7,-14.3" f'
    'ill="#1F2430" opacity="1"/> <path d="M300 20 L262 56" fill="none" stroke="#1F2430" stroke-'
    'opacity=".3" stroke-width="1.8" stroke-dasharray="1 6" stroke-linecap="round"/> <polygon t'
    'ransform="translate(258 60) rotate(-136)" points="0.0,-12.5 1.3,-10.9 1.3,-3.1 12.0,2.6 12'
    '.0,4.7 1.3,1.6 1.0,7.8 4.2,10.4 4.2,12.0 0.0,10.9 -4.2,12.0 -4.2,10.4 -1.0,7.8 -1.3,1.6 -1'
    '2.0,4.7 -12.0,2.6 -1.3,-3.1 -1.3,-10.9" fill="#1F2430" opacity="0.45"/> <g transform="tran'
    'slate(170 74)"><circle r="17" fill="#1F2430"/><path d="M-7 6 L-7 -1 L0 -7 L7 -1 L7 6 Z" fi'
    'll="#fff"/></g> </svg>'
)

AIRPORT = (
    '<svg viewBox="0 0 340 170" class="wizard-choice__art" width="340" height="170" preserveAsp'
    'ectRatio="xMidYMid slice" style="display: block" aria-hidden="true"> <defs><linearGradient'
    ' id="wizard-sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#A9CBEA"/><stop '
    'offset="1" stop-color="#E6F0F9"/></linearGradient> <linearGradient id="wizard-ground" x1="'
    '0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#C9D5E1"/><stop offset="1" stop-color'
    '="#DCE4EC"/></linearGradient></defs> <rect width="340" height="170" fill="url(#wizard-sky)'
    '"/> <g fill="#fff" opacity=".85"><ellipse cx="62" cy="40" rx="26" ry="8"/><ellipse cx="80"'
    ' cy="35" rx="16" ry="8"/><ellipse cx="282" cy="58" rx="22" ry="6"/><ellipse cx="296" cy="5'
    '4" rx="12" ry="6"/></g> <rect y="124" width="340" height="46" fill="url(#wizard-ground)"/>'
    ' <path d="M156 124 L184 124 L262 170 L78 170 Z" fill="#2B3140"/> <g stroke="#fff" stroke-w'
    'idth="2.2" stroke-linecap="round"><path d="M170 128 L170 132"/><path d="M170 138 L170 145"'
    '/><path d="M170 152 L170 163"/></g> <g fill="#fff"><path d="M94 166 L104 166 L103 170 L92 '
    '170 Z"/><path d="M110 166 L118 166 L117.5 170 L108.5 170 Z"/><path d="M222 166 L232 166 L2'
    '34 170 L223 170 Z"/><path d="M236 166 L246 166 L248 170 L237 170 Z"/></g> <path d="M166 12'
    '2 Q140 102 118 80" fill="none" stroke="#fff" stroke-width="2.2" stroke-dasharray="1 7" str'
    'oke-linecap="round"/><polygon transform="translate(108 64) rotate(-48) scale(1.6)" points='
    '"0.0,-16.3 1.7,-14.3 1.7,-4.1 15.6,3.4 15.6,6.1 1.7,2.0 1.4,10.2 5.4,13.6 5.4,15.6 0.0,14.'
    '3 -5.4,15.6 -5.4,13.6 -1.4,10.2 -1.7,2.0 -15.6,6.1 -15.6,3.4 -1.7,-4.1 -1.7,-14.3" fill="#'
    '1F2430"/> </svg>'
)

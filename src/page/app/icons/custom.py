"""Pictograms drawn for this game where Noto Emoji has none that fits (28 Dec 2026). 48 x 48 boxes, black strokes and fills;
build_icons.py turns the strokes into outlines and puts them in the icon font next to the Noto Emoji ones."""
W = 2.7
def g(body, w=W):
    return ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 48 48"><g fill="none" stroke="#000" stroke-width="%s" '
            'stroke-linecap="round" stroke-linejoin="round">%s</g></svg>') % (w, body)
F = 'fill="#000" stroke="none"'
CUSTOM = {
    'lighthouse': g('<path d="M18.5 42 21 19h6l2.5 23Z"/><path %s d="M20.3 26h7.4l.75 6.6h-8.9Z"/><path d="M18 19h12M20.5 19v-6h7v6M19 13l5-5 5 5Z"/>'
                    '<path d="M33 15.5 42 12M33.6 18.6 43 20M15 15.5 6 12M14.4 18.6 5 20M11 42h26"/>' % F),
    'pagoda': g('<path d="M24 3v6"/><path %s d="M24 7.5 33 14H15Zm-9.5 8.7h19l3 4.6h-25Zm-1.6 7h22.2l3 4.6H9.9Zm-1.5 7h25.2l3 4.6H8.4Z"/>'
                '<path d="M12 38h24M16 35v8M32 35v8M24 38v5M9 43h30"/>' % F, 2.4),
    'daruma': g('<path d="M24 5c10.5 0 17 7.6 17 18.5S34 43 24 43 7 34.4 7 23.5 13.500 5 24 5Z"/><path d="M14.500 20.500c0-6 4.500-8.500 9.500-8.500s9.500 2.500 9.500 8.500-4 9.500-9.500 9.500-9.500-3.500-9.500-9.500Z"/>'
                '<circle cx="19.600" cy="19.800" r="2.300" %s/><circle cx="28.600" cy="19.800" r="2.300" stroke-width="1.800"/><path d="M21.500 26h5M17 15.500l4 .8M31 15.500l-4 .8M13.500 35.500c3 2.500 6.500 3.500 10.500 3.500s7.500-1 10.500-3.500"/>' % F, 2.5),
    'origami': g('<path d="M4 19 17 23 24 9l5 14 15-10-9 18-10 8-9-8-4-7Z"/><path d="M17 23l8 16M29 23l-4 16M17 23l7-1 5 1M35 31l9 6-13-1.500M4 19l3 5.500 5 .5"/>', 2.4),
    'crossing': g('<path d="M24 22v21M18 43h12"/><path d="M13 6 35 20M35 6 13 20" stroke-width="5"/><circle cx="14.500" cy="29" r="4.600" %s/><circle cx="33.500" cy="29" r="4.600"/><path d="M19 29h10"/>' % F),
    'tunnel': g('<path d="M6 42V23C6 12.500 14 6 24 6s18 6.500 18 17v19"/><path %s d="M12.500 42V24.500C12.500 17 17.500 12.500 24 12.500S35.500 17 35.500 24.500V42Z"/>'
                '<path d="M4 42h40"/><path stroke="#fff" d="M21.500 41 23 26M26.500 41 25 26M20.300 36h7.400M21.300 31h5.400" stroke-width="1.700"/>' % F),
    'seatorii': g('<path d="M7 9c5 2 29 2 34 0" stroke-width="4"/><path d="M11 17h26M15.500 11v23M32.500 11v23M24 11v6"/><path d="M4 36c3.300-3 6.700-3 10 0s6.700 3 10 0 6.700-3 10 0 6.700 3 10 0M9 43c2.500-2 5-2 7.500 0s5 2 7.500 0 5-2 7.500 0 5 2 7.500 0"/>'),
    'ema': g('<path d="M24 5c-4 0-5 4.500-5 9M24 5c4 0 5 4.500 5 9"/><path d="M24 11 42 20v20H6V20Z"/><path d="M13 26h13M13 32h9"/><path d="M34 30.500c-2-3-6-.5-4 2.500l4 4.200 4-4.200c2-3-2-5.500-4-2.500Z" %s/>' % F),
    'gassho': g('<path d="M24 5 41 33H7Z"/><path d="M24 5 12.500 33M24 5v28M24 5l11.500 28" stroke-width="1.700"/><path d="M11 33v10h26V33M20 43v-7h8v7M6 43h36"/>'),
    'stairs': g('<path d="M5 43h9v-7h8v-7h8v-7h8v-7h5"/><path d="M29 6h15M31 10h11M33 6v9M40 6v9"/>'),
    'route': g('<circle cx="11" cy="37" r="5.500"/><circle cx="37" cy="11" r="5.500" %s/><path d="M16.500 37H31a7 7 0 0 0 0-14H18a6 6 0 0 1 0-12h13.500"/>' % F, 3),
    'hand': g('<path d="M15.200 12.200 5.800 15.600a2.500 2.500 0 0 0-1.500 3.200l7.200 19.800a2.500 2.500 0 0 0 3.200 1.500l3-1.100"/><rect x="18" y="8" width="24" height="32" rx="3" %s/><path stroke="#fff" d="M24 16h12M24 22h12M24 28h7" stroke-width="2.200"/>' % F),
    'cards': g('<path d="M13 13H8a2.500 2.500 0 0 0-2.500 2.500v25A2.500 2.500 0 0 0 8 43h17a2.500 2.500 0 0 0 2.500-2.500V39"/><rect x="17" y="5" width="25" height="33" rx="3"/>', 3.2),
    'waterfall': g('<path d="M6 8h9c3 0 4 2 4 5v18M42 8h-9c-3 0-4 2-4 5v18"/><path d="M24 7v25M21.500 12v14M26.500 12v14" stroke-width="2.300"/><path d="M5 38c3-3 6-3 9 0s6 3 10 0 7-3 10 0 6 3 9 0M12 44c3-2 6-2 9 0M27 44c3-2 6-2 9 0"/><path d="M6 8v18M42 8v18" stroke-width="2"/>'),
    'headtrain': g('<path d="M10 43V19C10 10 16 5 24 5s14 5 14 14v24"/><path %s d="M16 21c0-5 3-8.500 8-8.500s8 3.500 8 8.500v2.500H16Z"/><circle cx="16.500" cy="31" r="2.100" %s/><circle cx="31.500" cy="31" r="2.100" %s/><path d="M10 37.500h28M4 43h40"/>' % (F, F, F)),
    'inf': g('<path d="M14.5 15.500c-5 0-9 3.800-9 8.500s4 8.500 9 8.500c8.500 0 10.500-17 19-17 5 0 9 3.800 9 8.500s-4 8.500-9 8.500c-8.500 0-10.500-17-19-17Z"/>', 6),
    'close': g('<path d="M9 9 39 39M39 9 9 39"/>', 5),
    'swap': g('<path d="M15 41V8M15 7 6 16.500M15 7l9 9.500M33 7v33M33 41l-9-9.500M33 41l9-9.500"/>', 4.2),
    'check': g('<path d="M7 26 18.500 38 41 11"/>', 6),
}

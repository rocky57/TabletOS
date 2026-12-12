# TabletOS Modern UI: appended to the existing native GTK3 launcher at build time.
# Pure catalogue/appearance helpers are importable without GTK for Termux tests.

MODERN_VERSION = '0.6.6'
# AURORA_0610_CLEAN_HOME
# AURORA_0612_MICROSOFT
# AURORA_0615_MAINTENANCE_VERSION
MODERN_UI_REVISION = 'aurora-3.9-landscape-edge'
# Previous revision: aurora-3.1-tablet-experience
# id, caption, category, action type, immutable action, background, icon foreground
MODERN_APPS = (
    ('internet', 'Internet', 'Multimedia', 'web', 'https://www.google.com/', '#147bea', '#ffffff'),
    ('brave', 'Brave', 'Multimedia', 'brave', None, '#fa632d', '#ffffff'),
    ('youtube', 'AuroraTube', 'Multimedia', 'tube', 'https://www.youtube.com/', '#f5f7fc', '#e51b26'),
    ('netflix', 'Netflix', 'Multimedia', 'web', 'https://www.netflix.com/', '#11131b', '#ef2637'),
    ('max', 'HBO Max', 'Multimedia', 'web', 'https://www.hbomax.com/', '#4032aa', '#ffffff'),
    ('spotify', 'Spotify', 'Multimedia', 'web', 'https://open.spotify.com/', '#121b22', '#38dc80'),
    ('prime', 'Prime Video', 'Multimedia', 'web', 'https://www.primevideo.com/', '#0883ce', '#ffffff'),
    ('teams', 'Teams', 'Microsoft', 'web', 'https://teams.microsoft.com/', '#5758bd', '#ffffff'),
    ('onedrive', 'OneDrive', 'Microsoft', 'onedrive', None, '#1976d2', '#ffffff'),
    ('files', 'Pliki', 'System', 'files', None, '#1b9cee', '#ffffff'),
    ('movies', 'Filmy', 'Multimedia', 'movies', None, '#2253cf', '#ffffff'),
    ('docs', 'Dokumenty', 'Google', 'web', 'https://docs.google.com/document/', '#2979f2', '#ffffff'),
    ('sheets', 'Arkusze', 'Google', 'web', 'https://docs.google.com/spreadsheets/', '#15995d', '#ffffff'),
    ('slides', 'Prezentacje', 'Google', 'web', 'https://docs.google.com/presentation/', '#e6a51a', '#ffffff'),
    ('drive', 'Dysk Google', 'Google', 'web', 'https://drive.google.com/', '#f4f7fc', '#2068ce'),
    ('gmail', 'Gmail', 'Google', 'web', 'https://mail.google.com/', '#f7f8fc', '#d54843'),
    ('calendar', 'Kalendarz', 'Google', 'web', 'https://calendar.google.com/', '#307bfa', '#ffffff'),
    ('keep', 'Notatki', 'Google', 'web', 'https://keep.google.com/', '#e7aa16', '#ffffff'),
    ('maps', 'Mapy', 'Google', 'web', 'https://maps.google.com/', '#eaf2ff', '#2375e7'),
    ('terminal', 'Terminal', 'System', 'command', ('kgx', 'gnome-console', 'x-terminal-emulator'), '#18243a', '#ecf7ff'),
    ('settings', 'Ustawienia', 'System', 'command', ('phosh-mobile-settings', 'gnome-control-center'), '#586c85', '#ffffff'),
    ('performance', 'Wydajność', 'System', 'command', ('tabletos-performance-center',), '#137bca', '#ffffff'),
    ('updates', 'Aktualizacje', 'System', 'command', ('tabletos-update-ui',), '#6651da', '#ffffff'),
    ('wifi', 'Wi-Fi', 'System', 'panel', 'wifi', '#1971d4', '#ffffff'),
    ('bluetooth', 'Bluetooth', 'System', 'panel', 'bluetooth', '#3261dc', '#ffffff'),
    ('diagnostics', 'Diagnostyka', 'System', 'diagnostics', None, '#15867d', '#ffffff'),
    ('about', 'Informacje', 'System', 'about', None, '#7555cd', '#ffffff'),
)
MODERN_BY_ID = {a[0]: a for a in MODERN_APPS}
MODERN_DOCK = ('apps', 'files', 'internet', 'youtube', 'netflix', 'spotify', 'docs', 'terminal', 'settings', 'performance')
MODERN_CATEGORIES = ('Wszystkie', 'Multimedia', 'Google', 'Microsoft', 'System', 'Internet', 'Biuro', 'Grafika', 'Edukacja', 'Gry', 'Narzedzia', 'Inne', 'Ostatnio dodane')
MODERN_THEMES = {
    'aurora': ('Aurora 2', '#081537', '#153c83', '#533a8b', '#e36c9d', '#ffffff', '#e3eaff', 'rgba(20,33,69,0.69)', 'rgba(255,255,255,0.18)', '#39b8ff'),
    'midnight': ('Midnight', '#080f22', '#182f52', '#253056', '#34355f', '#f4f7ff', '#becde4', 'rgba(12,21,40,0.88)', 'rgba(255,255,255,0.10)', '#66d5ed'),
    'light': ('Jasny', '#c4e3ff', '#b9c9f8', '#d9c7f5', '#f8c7d7', '#18253c', '#384965', 'rgba(250,252,255,0.78)', 'rgba(255,255,255,0.40)', '#2566c8'),
    'lite': ('Lite', '#151e2b', '#151e2b', '#151e2b', '#151e2b', '#f1f5ff', '#bfcde0', '#202c3b', '#354255', '#7ec9e9'),
}
# Hand-authored geometric symbols; no external icon downloads or font glyph dependency.
_MODERN_SHAPES = {
    'brave': '<path d="M23 27l9-10 16 5 16-5 9 10 5 15-11 24-19 13-19-13-11-24Z" fill="#fff" stroke="none"/><path d="M32 36l8 6-5 6m29-12-8 6 5 6M39 54l9 5 9-5M48 59v9" stroke="#e95523" stroke-width="4"/>',
    'teams': '<circle cx="58" cy="30" r="11" fill="#d9d8ff" stroke="none"/><circle cx="76" cy="37" r="8" fill="#c2c1ff" stroke="none"/><path d="M45 43h28v18q0 15-14 15T45 61Z" fill="#a7a5f5" stroke="none"/><path d="M70 46h13v13q0 11-13 11Z" fill="#c2c1ff" stroke="none"/><rect x="18" y="31" width="40" height="40" rx="8" fill="#4646ad" stroke="none"/><path d="M28 42h20M38 42v19" stroke="#fff" stroke-width="5"/>',
    'onedrive': '<path d="M19 59q-5-13 8-20 1-13 16-14 13-12 28 3 12 0 16 15 11 8 4 21-4 8-17 8H34Q22 72 19 59Z" fill="#e9f4ff" stroke="none"/><path d="M18 57q9-15 24-7 11-16 27-9 13-3 19 13 4 15-12 18H33Q20 72 18 57Z" fill="#78c7ff" stroke="none"/>',
    'internet': '<circle cx="48" cy="48" r="24"/><ellipse cx="48" cy="48" rx="11" ry="24"/><path d="M24 48h48M30 35h36M30 61h36"/>',
    'youtube': '<rect x="20" y="29" width="56" height="38" rx="11" fill="currentColor" stroke="none"/><path d="M43 39l17 9-17 9Z" fill="#fff" stroke="none"/>',
    'netflix': '<path d="M34 22v52m28-52v52M34 22l28 52" stroke-width="12" stroke-linecap="square"/>',
    'max': '<path d="M21 62V34l14 19 13-19v28m9 0 10-28 10 28m-17-8h14" stroke-width="5"/>',
    'spotify': '<circle cx="48" cy="48" r="29" fill="currentColor" stroke="none"/><g stroke="#12221b" stroke-width="4.8"><path d="M29 40q20-6 39 5M33 49q17-4 31 5M37 58q13-3 24 4"/></g>',
    'prime': '<path d="M24 34h48v30H24z"/><path d="M44 40l13 9-13 9Z" fill="currentColor" stroke="none"/><path d="M30 71q19 10 36-2" stroke-width="3"/>',
    'files': '<path d="M21 33h20l7 8h27v29H21Z" fill="currentColor" stroke="none"/><path d="M21 30h20l7 8h27" stroke-opacity=".6"/>',
    'movies': '<rect x="22" y="37" width="52" height="34" rx="6"/><path d="M22 37l-3-12 52-8 3 12-52 8M33 23l10 11m9-14 10 11"/><path d="M44 45l13 9-13 9Z" fill="currentColor" stroke="none"/>',
    'docs': '<path d="M30 20h25l13 13v43H30Z" fill="currentColor" stroke="none"/><path d="M55 20v14h13M39 45h20M39 55h20M39 65h15" stroke="#2979f2" stroke-width="3"/>',
    'sheets': '<path d="M30 20h25l13 13v43H30Z" fill="currentColor" stroke="none"/><path d="M55 20v14h13M38 43h22v24H38zM38 51h22M38 59h22M49 43v24" stroke="#15995d" stroke-width="2.6"/>',
    'slides': '<path d="M30 20h25l13 13v43H30Z" fill="currentColor" stroke="none"/><path d="M55 20v14h13M38 43h22v18H38z" stroke="#b77e05" stroke-width="3"/>',
    'drive': '<path d="M40 23h18l21 36H61Z" fill="#f5b932" stroke="none"/><path d="M40 23 19 59l9 15 21-36Z" fill="#24a465" stroke="none"/><path d="M19 59h60l-9 15H28Z" fill="#397ce6" stroke="none"/>',
    'gmail': '<path d="M24 68V30l24 19 24-19v38" stroke-width="10"/><path d="M24 30l24 19 24-19" stroke="#b72b36" stroke-width="7"/>',
    'calendar': '<rect x="24" y="27" width="48" height="45" rx="6"/><path d="M24 40h48M35 21v14M61 21v14"/><path d="M39 49h17M48 49v14"/>',
    'keep': '<path d="M34 24h28v40H34zM40 71h16"/><path d="M42 34h12M42 43h12M42 52h8"/>',
    'maps': '<path d="M48 19c-15 0-23 11-23 23 0 15 23 35 23 35s23-20 23-35c0-12-8-23-23-23Z" fill="currentColor" stroke="none"/><circle cx="48" cy="41" r="9" fill="#fff" stroke="none"/>',
    'terminal': '<path d="M25 35l16 13-16 13M48 62h23" stroke-width="6"/>',
    'settings': '<circle cx="48" cy="48" r="19"/><circle cx="48" cy="48" r="7"/><path d="M48 20v9m0 38v9M20 48h9m38 0h9M28 28l7 7m26 26 7 7m0-40-7 7M35 61l-7 7" stroke-width="7"/>',
    'performance': '<path d="M24 65a27 27 0 1 1 48 0M48 48l14-17M30 48h3m30 0h3m-18-20v3"/><circle cx="48" cy="48" r="5" fill="currentColor" stroke="none"/>',
    'updates': '<path d="M72 43a25 25 0 0 0-43-13l-6 8m0-14v14h14M24 53a25 25 0 0 0 43 13l6-8m0 14V58H59"/>',
    'wifi': '<path d="M19 38q29-26 58 0M27 48q21-19 42 0M36 58q12-11 24 0"/><circle cx="48" cy="68" r="4" fill="currentColor" stroke="none"/>',
    'bluetooth': '<path d="M48 19v58l20-17-39-29m19-12 20 17-39 29"/>',
    'diagnostics': '<path d="M20 50h14l8-21 12 41 8-20h14" stroke-width="5"/>',
    'about': '<circle cx="48" cy="48" r="25"/><path d="M48 45v16M48 35h.1" stroke-width="7"/>',
    'apps': ''.join(f'<rect x="{x}" y="{y}" width="13" height="13" rx="3" fill="currentColor" stroke="none"/>' for x in (24,42,60) for y in (24,42,60)),
}


# Original artwork with finite, static paths and gradients. No external files,
# live blur, animation, or background browser. Fragment URLs refer only to SVG defs.
_MODERN_SHAPES.update({
    'internet': '<circle cx="48" cy="48" r="33" fill="#f8fbff" stroke="none"/><circle cx="48" cy="48" r="29" fill="#139de8" stroke="#b9ecff" stroke-width="1.5"/><g stroke="#fff" stroke-width="1.5">' + ''.join(f'<path d="M48 22v4" transform="rotate({i} 48 48)"/>' for i in range(0,360,15)) + '</g><path d="M31 65l11-23 23-11-11 23Z" fill="#eefbff" stroke="none"/><path d="M65 31 42 42 48 48Z" fill="#f04453" stroke="none"/><path d="M65 31 54 54 48 48Z" fill="#d92137" stroke="none"/><circle cx="48" cy="48" r="2.2" fill="#fff" stroke="none"/>',
    'youtube': '<rect x="16" y="27" width="64" height="42" rx="13" fill="#f20d27" stroke="none"/><path d="M40 36l22 12-22 12Z" fill="#fff" stroke="none"/>',
    'netflix': '<path d="M32 20h12v56l-12 2Zm20 0h12v58l-12-2Z" fill="#b6091d" stroke="none"/><path d="M32 20h12l20 58-13-3Z" fill="#ff3348" stroke="none"/>',
    'spotify': '<circle cx="48" cy="48" r="31" fill="#1ed760" stroke="none"/><g stroke="#102519" stroke-width="4.7"><path d="M26 40q22-7 43 5M30 50q19-5 35 5M35 59q14-3 25 4"/></g>',
    'files': '<path d="M17 33q0-5 5-5h19l8 7h25q5 0 5 5v27q0 5-5 5H22q-5 0-5-5Z" fill="#087dd2" stroke="none"/><path d="M17 42q0-5 5-5h52q5 0 5 5v26q0 5-5 5H22q-5 0-5-5Z" fill="#28b9ff" stroke="none"/><path d="M22 40h48" stroke="#b6ecff" stroke-width="2"/>',
    'docs': '<path d="M28 17h27l15 15v46H28Z" fill="#f8fbff" stroke="none"/><path d="M55 17v16h15" fill="#a8d5ff" stroke="none"/><path d="M37 43h24M37 52h24M37 61h18" stroke="#2875db" stroke-width="3.5"/>',
    'sheets': '<path d="M28 17h27l15 15v46H28Z" fill="#f7fff9" stroke="none"/><path d="M55 17v16h15" fill="#ade4bd" stroke="none"/><path d="M36 42h26v27H36zM36 51h26M36 60h26M49 42v27" stroke="#15995d" stroke-width="2.7"/>',
    'slides': '<path d="M28 17h27l15 15v46H28Z" fill="#fffef4" stroke="none"/><path d="M55 17v16h15" fill="#ffdd81" stroke="none"/><rect x="36" y="43" width="26" height="22" rx="2" stroke="#ce9406" stroke-width="3"/><path d="M41 59h16" stroke="#ce9406" stroke-width="2"/>',
    'gmail': '<path d="M22 68V30l26 20 26-20v38" stroke-width="10" stroke-linecap="square" stroke="#d93025"/><path d="M22 30v38" stroke-width="10" stroke="#4285f4" stroke-linecap="square"/><path d="M74 30v38" stroke-width="10" stroke="#34a853" stroke-linecap="square"/><path d="M22 30l26 20 26-20" stroke="#ea4335" stroke-width="9"/><path d="M74 30l-11 8" stroke="#fbbc04" stroke-width="9"/>',
    'calendar': '<rect x="18" y="22" width="60" height="54" rx="9" fill="#fff" stroke="none"/><path d="M18 31q0-9 9-9h42q9 0 9 9v8H18Z" fill="#ee4453" stroke="none"/><path d="M32 18v12M64 18v12" stroke="#e1e7f2" stroke-width="5"/><path d="M36 49h10v9H36v10h12M60 49v19" stroke="#25344c" stroke-width="3.5"/>',
    'terminal': '<rect x="17" y="20" width="62" height="56" rx="11" fill="#101621" stroke="#627186" stroke-width="1.3"/><path d="M27 37l13 11-13 11M47 61h23" stroke="#f0f7ff" stroke-width="5"/>',
    'settings': '<circle cx="48" cy="48" r="30" fill="#c6d0dc" stroke="#f2f5fa" stroke-width="1.5"/><circle cx="48" cy="48" r="23" fill="#546277" stroke="#1c293d" stroke-width="3"/>' + ''.join(f'<path d="M48 20v8" stroke="#e6edf7" stroke-width="5" transform="rotate({i} 48 48)"/>' for i in range(0,360,30)) + '<circle cx="48" cy="48" r="13" fill="#bac6d8" stroke="#1d2c40" stroke-width="3"/><circle cx="48" cy="48" r="5" fill="#40506a" stroke="none"/>',
    'performance': '<path d="M21 66a30 30 0 1 1 54 0" stroke="#e9f9ff" stroke-width="5"/><g stroke="#a8e8ff" stroke-width="2.5">' + ''.join(f'<path d="M48 23v6" transform="rotate({i} 48 48)"/>' for i in range(-120,121,30)) + '</g><path d="M48 49l16-20" stroke="#fff" stroke-width="4.5"/><circle cx="48" cy="49" r="5.5" fill="#fff" stroke="none"/>',
})

_MODERN_TILE_COLORS = {
    'brave': ('#ff8b42','#e94224'),
    'teams': ('#9291ef','#4546ae'), 'onedrive': ('#42b5ff','#1459bd'),
    'internet': ('#ffffff','#dce8f9'), 'files': ('#fcfdff','#d7e6fb'),
    'youtube': ('#ffffff','#e3e9f5'), 'netflix': ('#242a35','#090b12'),
    'spotify': ('#1d292d','#070f15'), 'docs': ('#4a9eff','#1559ca'),
    'sheets': ('#38c977','#107846'), 'slides': ('#ffd155','#d18b09'),
    'drive': ('#ffffff','#dce8f9'), 'gmail': ('#ffffff','#e4e9f2'),
    'calendar': ('#ffffff','#e4e9f2'), 'settings': ('#d4dce9','#75849a'),
    'terminal': ('#344257','#131b2b'), 'performance': ('#22c7ff','#1763d2'),
    'max': ('#8461ec','#21176a'), 'apps': ('#33bbff','#1459d5'),
    'prime': ('#12b8ec','#0764b3'), 'movies': ('#49d6ff','#1766cb'),
    'keep': ('#ffcc42','#dca010'), 'maps': ('#fdfefe','#dce9f8'),
    'updates': ('#4599ff','#4643c5'), 'wifi': ('#3eb9ff','#1956c6'),
    'bluetooth': ('#688dff','#3e46c9'), 'diagnostics': ('#22c7a6','#087d70'),
    'about': ('#a080ff','#6942c4'),
}

def modern_svg(app_id):
    bg, fg = ('#177bee', '#ffffff') if app_id == 'apps' else MODERN_BY_ID[app_id][-2:]
    hi, lo = _MODERN_TILE_COLORS.get(app_id, (bg, bg))
    shape = _MODERN_SHAPES[app_id].replace('currentColor', fg)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="96" height="96" viewBox="0 0 96 96">'
            f'<defs><linearGradient id="tile" x1="0" y1="0" x2="0.25" y2="1"><stop offset="0" stop-color="{hi}"/><stop offset="1" stop-color="{lo}"/></linearGradient></defs>'
            '<rect x="4" y="7" width="88" height="88" rx="23" fill="#050c20" opacity=".28"/>'
            '<rect x="3" y="2" width="90" height="90" rx="23" fill="url(#tile)" stroke="#fff" stroke-opacity=".19"/>'
            '<path d="M26 3h44a22 22 0 0 1 22 22v5H4v-5A22 22 0 0 1 26 3Z" fill="#fff" opacity=".075"/>'
            f'<g stroke="{fg}" fill="none" stroke-width="4" stroke-linecap="round" stroke-linejoin="round">{shape}</g></svg>')


def modern_wallpaper_svg(name):
    # SVG is decoded by GTK/librsvg; drawn once for a given allocation/theme.
    # The curves evoke the original Aurora mock rather than a plain CSS gradient.
    _, a, b, c, d, *_ = MODERN_THEMES[name]
    if name == 'lite':
        return f'<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="800" viewBox="0 0 1280 800"><rect width="1280" height="800" fill="{a}"/></svg>'
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="800" viewBox="0 0 1280 800">
<defs>
  <linearGradient id="base" x1="0" y1="0" x2="1" y2="1"><stop stop-color="{a}"/><stop offset=".55" stop-color="{b}"/><stop offset="1" stop-color="{c}"/></linearGradient>
  <linearGradient id="fold" x1="0" y1="0" x2=".8" y2="1"><stop stop-color="{b}"/><stop offset=".48" stop-color="{c}"/><stop offset="1" stop-color="{d}"/></linearGradient>
  <linearGradient id="wave" x1="0" y1=".2" x2="1" y2=".9"><stop stop-color="{a}"/><stop offset=".48" stop-color="{b}"/><stop offset="1" stop-color="{d}"/></linearGradient>
  <radialGradient id="glow" cx=".77" cy=".73" r=".62"><stop stop-color="{d}" stop-opacity=".64"/><stop offset="1" stop-color="{c}" stop-opacity="0"/></radialGradient>
</defs>
<rect width="1280" height="800" fill="url(#base)"/>
<path d="M-50 -40H545C585 111 671 253 795 296S1051 222 1150 92L1250-40H1320V-50Z" fill="url(#wave)"/>
<path d="M-80 246C103 178 199 255 364 410S669 701 837 623 1086 328 1360 350V850H-80Z" fill="url(#fold)"/>
<path d="M-100 610C103 535 228 595 383 661S704 825 927 625 1102 454 1380 491V850H-100Z" fill="url(#wave)"/>
<path d="M-50 800C152 688 281 709 405 747S683 831 790 776 1018 645 1300 661V850H-50Z" fill="{a}" opacity=".39"/>
<rect width="1280" height="800" fill="url(#glow)"/>
</svg>'''


def modern_ring_svg(theme, fraction, color, value):
    # The numeric display is generated from real readings, not mock data.
    import html, math
    fg = MODERN_THEMES[theme][5]
    fraction = max(0., min(1., float(fraction)))
    length = 2 * math.pi * 33
    amount = length*fraction
    dash = f'{amount:.4f} {length:.4f}'
    ring = (f'<circle cx="43" cy="43" r="33" stroke="{color}" stroke-width="8" fill="none" stroke-linecap="round" stroke-dasharray="{dash}" transform="rotate(-90 43 43)"/>' if fraction > 0 else '')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="86" height="86" viewBox="0 0 86 86">'
            f'<circle cx="43" cy="43" r="33" stroke="{fg}" stroke-opacity=".15" stroke-width="8" fill="none"/>{ring}'
            f'<text x="43" y="49" text-anchor="middle" font-family="sans-serif" font-size="18" font-weight="bold" fill="{fg}">{html.escape(value)}</text></svg>')


def modern_date_label(now):
    weekdays = ('Poniedziałek','Wtorek','Środa','Czwartek','Piątek','Sobota','Niedziela')
    months = ('stycznia','lutego','marca','kwietnia','maja','czerwca','lipca','sierpnia','września','października','listopada','grudnia')
    return f'{weekdays[now.weekday()]}, {now.day} {months[now.month-1]}'


def modern_theme_css(name):
    import base64
    label, a, b, c, d, fg, muted, panel, hover, accent = MODERN_THEMES[name]
    background = ''
    if name != 'lite':
        encoded = base64.b64encode(modern_wallpaper_svg(name).encode()).decode('ascii')
        background = f'background-image: url("data:image/svg+xml;base64,{encoded}"); background-size: cover; background-position: center;'
    # All backgrounds are static. Only the small metrics redraw on their timer.
    return f'''
#tabletos-modern {{ background-color: {a}; {background} color: {fg}; }}
#tabletos-modern-header {{ background-image: none; background-color: {a}; color: {fg}; border: 0; box-shadow: none; min-height: 34px; padding: 3px 14px; }}
#tabletos-modern-header label {{ color: {fg}; }}
#tabletos-modern-header button {{ background-image: none; background-color: transparent; color: {fg}; border: 0; box-shadow: none; border-radius: 12px; min-width: 34px; min-height: 34px; }}
#tabletos-modern-header button:hover {{ background-color: {hover}; }}
#tabletos-modern label {{ color: {fg}; }}
#tabletos-modern .muted {{ color: {muted}; font-size: 13px; }}
#tabletos-modern .clock {{ font-size: 72px; font-weight: 300; }}
#tabletos-modern .connection-value {{ font-size: 19px; font-weight: bold; }}
#tabletos-modern .date {{ font-size: 19px; color: {fg}; }}
#tabletos-modern .section {{ font-size: 15px; font-weight: bold; }}
#tabletos-modern .metric {{ font-size: 15px; font-weight: bold; }}
#tabletos-modern .modern-card, #tabletos-modern .modern-dock {{ background-color: {panel}; border-radius: 23px; border: 1px solid {hover}; padding: 15px; }}
#tabletos-modern .modern-dock {{ border-radius: 25px; padding: 7px 15px; }}
#tabletos-modern button.modern-app {{ background-image: none; background-color: transparent; color: {fg}; border: 1px solid transparent; border-radius: 18px; box-shadow: none; padding: 3px; }}
#tabletos-modern button.modern-app:hover, #tabletos-modern button.modern-app:focus, #tabletos-modern button.modern-app:active {{ background-color: {hover}; border-color: {hover}; }}
#tabletos-modern button.modern-app label {{ color: {fg}; font-size: 14px; font-weight: 500; }}
#tabletos-modern entry, #tabletos-modern combobox button {{ border-radius: 14px; min-height: 34px; }}
#tabletos-modern progressbar trough {{ min-height: 9px; background-color: {hover}; border: none; border-radius: 5px; }}
#tabletos-modern progressbar progress {{ min-height: 9px; background-image: none; background-color: {accent}; border: none; border-radius: 5px; }}
#tabletos-modern scrolledwindow, #tabletos-modern viewport, #tabletos-modern flowbox {{ background-color: transparent; }}
'''


# BEGIN TABLETOS_LIVE_CATALOG_V1
# The curated Aurora shortcuts stay immutable. Installed applications are a
# separate desktop-ID namespace; Gio handles Exec, Terminal and DBusActivation.
MODERN_NATIVE = {}
MODERN_SEARCH_TERMS = {}
MODERN_RECENT = set()
MODERN_CATALOG_CATEGORIES = ('Internet', 'Biuro', 'Grafika', 'Edukacja', 'Gry', 'Narzedzia', 'Inne', 'Ostatnio dodane')


def modern_native_category(value):
    tags = set((value or '').split(';'))
    for names, label in ((('AudioVideo','Audio','Video','Player'), 'Multimedia'),
                         (('Education','Science'), 'Edukacja'),
                         (('Game',), 'Gry'), (('Graphics',), 'Grafika'),
                         (('Office',), 'Biuro'), (('Network',), 'Internet'),
                         (('Settings','System'), 'System'),
                         (('Utility','Development'), 'Narzedzia')):
        if tags.intersection(names):return label
    return 'Inne'


def modern_desktop_id(value):
    import re
    return isinstance(value,str) and len(value)<=255 and bool(re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.+@-]*\.desktop',value))


def modern_catalog_snapshot(apps, aurora_collection=False):
    # Only skip explicit aliases for existing curated shortcuts; distinct
    # applications sharing an executable must not disappear.
    aliases={'thunar.desktop','org.gnome.console.desktop','org.gnome.settings.desktop',
             'gnome-control-center.desktop','brave-browser.desktop','com.brave.browser.desktop',
             'tabletos-performance.desktop','tabletos-health.desktop','tabletos-update.desktop',
             'tabletos-launcher.desktop'}
    if aurora_collection:aliases.update(('tabletos-kids.desktop','tabletos-support.desktop'))
    native={}; rows={}; terms={}; icons={}
    for app in apps:
        try:
            did=app.get_id()
            if not modern_desktop_id(did) or did.lower() in aliases or not app.should_show():continue
            key='desktop:'+did
            if key in rows:continue
            label=(app.get_display_name() or app.get_name() or did).strip()[:160]
            if not label:continue
            category=modern_native_category(getattr(app,'get_categories',lambda:None)())
            keywords=getattr(app,'get_keywords',lambda:[])() or []
            generic=getattr(app,'get_generic_name',lambda:None)() or ''
            desc=app.get_description() or ''
            terms[key]=' '.join([did,generic,desc,*keywords])[:1000]
            icon=app.get_icon();icons[key]=icon.to_string() if icon else ''
            rows[key]=(key,label,category,'desktop',did,'#315a91','#ffffff');native[key]=app
        except (AttributeError,TypeError,ValueError,RuntimeError):continue
    return rows,native,terms,icons


def modern_catalog_state(raw=None):
    raw=raw if isinstance(raw,dict) else {}
    def ids(name,maximum=2048):
        data=raw.get(name)
        if not isinstance(data,list):return []
        out=[];seen=set()
        for item in data[:maximum*2]:
            if not isinstance(item,str) or item in seen:continue
            if item not in MODERN_BY_ID and item!='apps' and not (item.startswith('desktop:') and modern_desktop_id(item[8:])):continue
            seen.add(item);out.append(item)
            if len(out)==maximum:break
        return out
    return {'initialized':raw.get('initialized') is True,'known':ids('known'),
            'recent':ids('recent',40),'order':ids('order'),'hidden':ids('hidden'),
            'dock':ids('dock',16) if isinstance(raw.get('dock'),list) else None}


def modern_catalog_reconcile(raw, rows):
    state=modern_catalog_state(raw)
    base=[a[0] for a in MODERN_APPS]
    native=sorted(rows,key=lambda key:(rows[key][1].casefold(),key))
    ordered=base+native;available=set(ordered)
    previous=set(state['known']);new=[k for k in native if k not in previous] if state['initialized'] else []
    state['known']=native;state['initialized']=True
    state['recent']=(new+[k for k in state['recent'] if k in rows and k not in new])[:40]
    state['order']=[k for k in state['order'] if k in available]
    known_order=set(state['order']);state['order'].extend(k for k in ordered if k not in known_order)
    state['hidden']=[k for k in state['hidden'] if k in available]
    if state['dock'] is not None:
        state['dock']=['apps']+[k for k in state['dock'] if k in available and k not in state['hidden']][:15]
    return state


def modern_catalog_dock(state):
    entries=state['dock'] if state['dock'] is not None else MODERN_DOCK
    return ['apps']+[k for k in entries if k!='apps' and k in state['order'] and k not in state['hidden']][:15]


def modern_catalog_change(state, action, key=None):
    # Mutates the validated in-memory state, never a package or desktop file.
    if action=='restore':state['hidden']=[];return True
    if action=='reset':state['dock']=None;state['hidden']=[];state['order']=[];return True
    if key=='apps' or key not in state['order']:return False
    if action in ('pin','unpin','hide'):
        dock=modern_catalog_dock(state)
        if action=='pin':
            if key in state['hidden']:state['hidden'].remove(key)
            if key not in dock and len(dock)>=16:return False
            state['dock']=['apps',key]+[k for k in dock if k not in ('apps',key)]
        elif action=='unpin':state['dock']=[k for k in dock if k!=key]
        else:
            if key not in state['hidden']:state['hidden'].append(key)
            state['dock']=[k for k in dock if k!=key] if key in dock else state['dock']
        return True
    if action in ('earlier','later'):
        order=state['order'];index=order.index(key);target=index+(-1 if action=='earlier' else 1)
        if not 0<=target<len(order):return False
        order[index],order[target]=order[target],order[index];return True
    return False


def modern_catalog_file():
    from pathlib import Path
    import os
    return Path(os.environ.get('XDG_CONFIG_HOME') or str(Path.home()/'.config'))/'tabletos'/'launcher-catalog.json'


def modern_catalog_load(path):
    import json
    try:
        if path.stat().st_size>512000:return modern_catalog_state()
        return modern_catalog_state(json.loads(path.read_text()))
    except (OSError,ValueError,TypeError):return modern_catalog_state()


def modern_catalog_save(path,state):
    import json,os,tempfile
    from pathlib import Path
    path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix='.launcher-catalog-',dir=path.parent)
    try:
        with os.fdopen(fd,'w',encoding='utf-8') as stream:
            json.dump(state,stream,ensure_ascii=False,indent=2);stream.write('\n')
        os.replace(name,path)
    finally:Path(name).unlink(missing_ok=True)


# END TABLETOS_LIVE_CATALOG_V1


def modern_match(app, query, category):
    import unicodedata
    def norm(s):
        s = s.casefold().replace('ł', 'l')
        return ''.join(x for x in unicodedata.normalize('NFKD', s) if not unicodedata.combining(x))
    hay = norm(' '.join(app[:3]) + ' ' + (str(app[4]) if app[3] in ('web','desktop') else '') + ' ' + MODERN_SEARCH_TERMS.get(app[0],''))
    in_category = category == 'Wszystkie' or app[2] == category or (category == 'Ostatnio dodane' and app[0] in MODERN_RECENT)
    return in_category and all(t in hay for t in norm(query).split())


def modern_cpu(previous, text):
    try:
        line = text.splitlines()[0].split()
        if line[0] != 'cpu': return None, None
        ticks = [int(x) for x in line[1:9]]
        if len(ticks) < 4: return None, None
        state = (sum(ticks), ticks[3] + (ticks[4] if len(ticks) > 4 else 0))
        if previous is None: return state, None
        total, idle = state[0] - previous[0], state[1] - previous[1]
        if total <= 0 or idle < 0: return state, None
        return state, max(0, min(100, round(100 * (total-idle) / total)))
    except (ValueError, IndexError): return None, None


def modern_zram(sys_block):
    logical = physical = capacity = 0
    for p in sys_block.glob('zram[0-9]*'):
        try:
            vals = (p/'mm_stat').read_text().split()
            zlogical, zphysical = int(vals[0]), int(vals[2])
            zcapacity = int((p/'disksize').read_text())
            if min(zlogical, zphysical, zcapacity) < 0: continue
            logical += zlogical; physical += zphysical; capacity += zcapacity
        except (OSError, ValueError, IndexError): continue
    return logical, physical, capacity


def modern_browser_command(url, which):
    # Fixed HTTPS URLs only. One normal Chromium profile; no per-app profiles,
    # no background browser process started by the launcher, no security bypasses.
    from urllib.parse import urlsplit
    u = urlsplit(url)
    if u.scheme != 'https' or not u.hostname or u.username or u.password:
        raise ValueError('Only HTTPS web applications are supported')
    helper = which('tabletos-web')
    if helper: return [helper, '--url', url]
    # Compatibility only; the packaged image always installs tabletos-web.
    firefox = which('firefox-esr') or which('firefox')
    drm = u.hostname.lower() in ('www.netflix.com','www.primevideo.com','www.hbomax.com','www.max.com','open.spotify.com')
    if drm and firefox: return [firefox, '--new-window', url]
    browser = which('chromium') or which('chromium-browser')
    return [browser, '--disable-background-mode', '--app=' + url] if browser else ([firefox, '--new-window', url] if firefox else None)


def modern_network_status(sys_net):
    # Link state only, not a claim that the internet is reachable.
    try:
        for entry in sorted(sys_net.iterdir()):
            if entry.name == 'lo': continue
            try:
                if (entry/'operstate').read_text().strip() != 'up': continue
                if (entry/'wireless').is_dir() or entry.name.startswith('wl'):
                    return 'Wi-Fi aktywne'
                return 'Sieć aktywna'
            except OSError: continue
    except OSError: pass
    return 'Brak aktywnego łącza'


def modern_image_version():
    try: return Path('/usr/share/tabletos/image-version').read_text().strip()
    except OSError: return MODERN_VERSION


def modern_pref_path():
    return Path(os.environ.get('XDG_CONFIG_HOME', str(Path.home()/'.config'))) / 'tabletos' / 'modern-theme'


def modern_arg(name):
    return next((x.split('=', 1)[1] for x in sys.argv[1:] if x.startswith(name+'=')), None)


def modern_read_theme():
    value = modern_arg('--theme')
    if value not in MODERN_THEMES:
        try: value = modern_pref_path().read_text().strip()
        except OSError: value = 'aurora'
    return value if value in MODERN_THEMES else 'aurora'


def modern_save_theme(name):
    import tempfile
    if name not in MODERN_THEMES or '--smoke-test' in sys.argv: return
    p = modern_pref_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', dir=p.parent, delete=False) as f:
            temp = Path(f.name); f.write(name+'\n')
        temp.replace(p)
    finally:
        if temp is not None: temp.unlink(missing_ok=True)


def modern_app_list(window):
    if getattr(window,'modern_list_open',False): return
    window.modern_list_open = True
    d = Gtk.Dialog(title='Zainstalowane aplikacje', transient_for=window, flags=0)
    d.set_default_size(620, 480); d.add_button('Zamknij', Gtk.ResponseType.CLOSE)
    scroll = Gtk.ScrolledWindow(); scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    box = Gtk.ListBox(); box.set_selection_mode(Gtk.SelectionMode.NONE)
    for key in ('teams','onedrive','brave'):
        b=Gtk.Button(label=MODERN_BY_ID[key][1]); b.set_size_request(-1,46)
        def open_ms(_b, k=key):
            d.response(Gtk.ResponseType.CLOSE)
            GLib.idle_add(lambda: (modern_launch(window,k),False)[1])
        b.connect('clicked',open_ms);box.add(b)
    apps = sorted((a for a in Gio.AppInfo.get_all() if a.should_show()), key=lambda a:a.get_display_name().casefold())
    for app in apps:
        b = Gtk.Button(label=app.get_display_name()); b.set_size_request(-1, 46)
        def go(_button, a=app):
            try: a.launch([], None); d.response(Gtk.ResponseType.CLOSE)
            except GLib.Error as err: modern_error(window, str(err))
        b.connect('clicked', go); box.add(b)
    scroll.add(box); d.get_content_area().pack_start(scroll,True,True,6)
    d.modern_edge = modern_install_edge_drag(d, lambda action:modern_dialog_navigation(d,action))
    d.show_all()
    try: d.run()
    finally:
        d.destroy(); window.modern_list_open = False


def modern_error(window, text):
    d = Gtk.MessageDialog(transient_for=window, flags=0, message_type=Gtk.MessageType.INFO,
                          buttons=Gtk.ButtonsType.OK, text=text)
    d.run(); d.destroy()


def modern_launch(window, app_id):
    if app_id == 'apps': modern_app_list(window); return
    _, _, _, kind, value, _, _ = MODERN_BY_ID[app_id]
    if kind == 'desktop':
        try:
            app=Gio.DesktopAppInfo.new(value)
            if app is None or not app.should_show():raise RuntimeError('Aplikacja niedostepna. Odswiez katalog.')
            if not app.launch([],None):raise RuntimeError('Nie udalo sie uruchomic aplikacji.')
        except (GLib.Error,OSError,RuntimeError) as err:modern_error(window,str(err))
        return
    if kind == 'diagnostics':
        if shutil.which('tabletos-health-check'): subprocess.Popen(['tabletos-health-check'])
        else: diagnostics(window)
    elif kind == 'about': about(window)
    elif kind == 'onedrive': modern_onedrive_dialog(window)
    elif kind == 'tube': modern_tube_dialog(window)
    elif kind == 'brave': modern_try_brave(window)
    elif kind == 'web':
        try:
            cmd = modern_browser_command(value, shutil.which)
            if not cmd: raise RuntimeError('No browser available')
            child = Gio.Subprocess.new(cmd, Gio.SubprocessFlags.NONE)
            def completed(proc, result):
                try: proc.wait_check_finish(result)
                except GLib.Error:
                    folder = Path(os.environ.get('XDG_STATE_HOME', str(Path.home()/'.local/state'))) / 'tabletos' / 'web'
                    if window.get_visible(): modern_error(window, 'Browser startup failed. Logs: '+str(folder))
            child.wait_check_async(None, completed)
        except (GLib.Error, OSError, ValueError, RuntimeError) as err: modern_error(window, str(err))
    elif kind == 'files': launch(window, ('xdg-open', GLib.get_home_dir()))
    elif kind == 'movies': launch(window, ('xdg-open', GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_VIDEOS) or GLib.get_home_dir()))
    elif kind == 'panel': launch(window, ('panel', value))
    else: launch(window, value)


def modern_label(text='', style=None):
    label = Gtk.Label(label=text, xalign=0)
    if style: label.get_style_context().add_class(style)
    return label


def modern_box(vertical=True, spacing=8, style=None):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL, spacing=spacing)
    if style: box.get_style_context().add_class(style)
    return box


def modern_layout_metrics(window, grid, scroll, dock_scroll):
    # GTK logical pixels; recomputed after output modes change, not cached at startup.
    monitor = Gdk.Display.get_default().get_monitor_at_window(window.get_window())
    if monitor is None: return (0,0,0,0,0,False)
    rect=monitor.get_geometry(); width=window.get_allocated_width(); height=window.get_allocated_height()
    children=[c for c in grid.get_children() if c.get_visible() and c.get_child_visible()]
    first=min((c.get_allocation().y for c in children),default=-1)
    columns=sum(c.get_allocation().y==first for c in children)
    dock_adj=dock_scroll.get_hadjustment(); grid_adj=scroll.get_vadjustment()
    fits=(dock_adj.get_upper() <= dock_adj.get_page_size()+2 and grid_adj.get_upper() <= grid_adj.get_page_size()+2)
    return width,height,rect.width,rect.height,columns,fits


def modern_layout_ready(metrics):
    w,h,mw,mh,cols,fits=metrics
    if not mw or not mh or w < mw*.95 or h < mh*.90 or w > mw+2 or h > mh+2: return False
    if mw>=1150 and mh>=740 and mw>mh:
        return cols==6 and fits
    return cols>=2


def modern_ready_marker(window, theme, metrics):
    # A mapped native launcher is required by CI in addition to the live shell
    # and QEMU framebuffer; never write a marker in host/Xvfb smoke tests.
    runtime = os.environ.get('XDG_RUNTIME_DIR')
    if '--home' not in sys.argv or '--smoke-test' in sys.argv or not runtime: return
    folder = Path(runtime)
    try:
        if folder.stat().st_uid != os.getuid(): return
        p = folder/'tabletos-modern-ready'
        p.write_text(f'{MODERN_VERSION} {os.getpid()} {theme} '+ ' '.join(map(str,metrics[:5]))+'\n')
        def cleanup(_w):
            try:
                if p.read_text().split()[1] == str(os.getpid()): p.unlink()
            except (OSError, IndexError): pass
        window.connect('destroy', cleanup)
    except OSError as err: print('Modern UI readiness marker:', err, file=sys.stderr)


def modern_edge_action(x, y, dx, dy, width, height):
    # Edge-only single-finger navigation. Ordinary vertical scrolling and
    # horizontal category swipes are unchanged; diagonal gestures are ignored.
    if width <= 0 or height <= 0: return None
    # Keep the existing 85px start region; tolerate a shorter upward drag
    # in a landscape-shaped Aurora window without claiming more app content.
    landscape = width > height
    if y >= height-85 and dy <= (-48 if landscape else -75) and abs(dy) >= (1.25 if landscape else 1.5)*abs(dx): return 'menu'
    if x >= width-65 and dx <= -75 and abs(dx) >= 1.5*abs(dy): return 'back'
    return None


def modern_install_edge_drag(widget, callback, allowed=('menu','back')):
    drag = Gtk.GestureDrag.new(widget)
    drag.set_touch_only(False)
    drag.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
    start = [None]; recognized=[None]
    def begin(gesture,x,y):
        w,h=widget.get_allocated_width(),widget.get_allocated_height()
        start[0]=(x,y,w,h); recognized[0]=None
        if not (('menu' in allowed and y>=h-85) or ('back' in allowed and x>=w-65)):
            start[0]=None; gesture.set_state(Gtk.EventSequenceState.DENIED)
    def action(dx,dy):
        if start[0] is None: return None
        x,y,w,h=start[0]
        a=modern_edge_action(x,y,dx,dy,w,h)
        return a if a in allowed else None
    def update(gesture,dx,dy):
        a=action(dx,dy)
        if a and recognized[0] is None:
            recognized[0]=a; gesture.set_state(Gtk.EventSequenceState.CLAIMED)
    def end(gesture,dx,dy):
        a=recognized[0] or action(dx,dy); start[0]=None; recognized[0]=None
        if a:
            gesture.set_state(Gtk.EventSequenceState.CLAIMED)
            callback(a)
    drag.connect('drag-begin',begin); drag.connect('drag-update',update); drag.connect('drag-end',end)
    return drag


def modern_swipe_category(index, dx, dy, count):
    if count < 2 or abs(dx)<70 or abs(dx)<abs(dy)*1.6: return index
    return (index + (1 if dx<0 else -1)) % count


def modern_mode_state():
    import json, time
    try:
        runtime=os.environ.get('XDG_RUNTIME_DIR')
        if not runtime: return None
        state=json.loads((Path(runtime)/'tabletos-mode.json').read_text())
        if not isinstance(state,dict) or not 0<=time.monotonic()-state.get('monotonic',-1000)<=90: return None
        return state
    except (OSError,ValueError,TypeError): return None


# AURORA_069_EXPERIENCE
# All geometry uses logical monitor pixels, not a possibly oversized window.
def modern_screen_policy(width, height):
    if width <= 0 or height <= 0:
        return None
    portrait = height > width
    compact = portrait or width < 1000
    if compact:
        columns = max(2, min(4, (width - 100) // 116))
    else:
        columns = 6 if width >= 1150 else 4
    return {'portrait': portrait, 'compact': compact, 'columns': columns,
            'stack': width < 640, 'bottom': 44 if portrait else 32}


def modern_shell_version():
    try: return Path('/usr/share/tabletos/shell-version').read_text().strip()
    except OSError: return '0.6.16'


# AURORA_0611_NAVIGATION: no visible navigation bars, no raw input capture.
def modern_gesture_choice(action, keyboard_visible, browser=False):
    if action == 'menu': return 'home'
    if action != 'back': return None
    if keyboard_visible is True: return 'hide-keyboard'
    if keyboard_visible is not False: return None
    return 'browser-back' if browser else 'escape'


def modern_short_command(args, timeout=1.2):
    import subprocess
    try:
        p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,timeout=timeout)
        return p.returncode==0,p.stdout.strip()
    except (OSError,subprocess.SubprocessError): return False,''


def modern_osk_visible():
    ok,out=modern_short_command(['/usr/bin/busctl','--user','--auto-start=no','get-property','sm.puri.OSK0','/sm/puri/OSK0','sm.puri.OSK0','Visible'],.6)
    if not ok:
        ok,out=modern_short_command(['/usr/bin/busctl','--user','--auto-start=no','call','sm.puri.OSK0','/sm/puri/OSK0','sm.puri.OSK0','GetVisible'],.6)
    return {'b true':True,'b false':False}.get(out) if ok else None


def modern_hide_osk():
    return modern_short_command(['/usr/bin/busctl','--user','--auto-start=no','call','sm.puri.OSK0','/sm/puri/OSK0','sm.puri.OSK0','SetVisible','b','false'],.8)[0]


def modern_session_unlocked():
    ok,out=modern_short_command(['/usr/bin/busctl','--user','--auto-start=no','call','org.gnome.ScreenSaver','/org/gnome/ScreenSaver','org.gnome.ScreenSaver','GetActive'],.8)
    return ok and out=='b false'


def modern_dialog_navigation(dialog,action):
    visible=modern_osk_visible()
    if visible is True:
        modern_hide_osk()
        if action=='back': return
    dialog.response(Gtk.ResponseType.CLOSE)


def modern_add_feedback(overlay):
    # The chevrons occupy no layout space and cannot receive input.
    import time
    labels={}
    for action,symbol in (('menu','⌃'),('back','‹')):
        label=Gtk.Label(); label.set_markup('<span foreground="#d7eaff" size="xx-large" weight="bold">'+symbol+'</span>')
        label.set_halign(Gtk.Align.CENTER if action=='menu' else Gtk.Align.END)
        label.set_valign(Gtk.Align.END if action=='menu' else Gtk.Align.CENTER)
        label.set_no_show_all(True); overlay.add_overlay(label); overlay.set_overlay_pass_through(label,True)
        labels[action]=label
    source=[0]
    def flash(action):
        if action not in labels:return
        if source[0]:GLib.source_remove(source[0]);source[0]=0
        for label in labels.values():label.hide()
        label=labels[action];start=time.monotonic();label.set_opacity(1);label.show()
        def tick():
            t=min(1.,(time.monotonic()-start)/.22)
            if action=='menu':label.set_margin_bottom(14+int(28*t))
            else:label.set_margin_end(8+int(26*t))
            label.set_opacity(1-t)
            if t>=1:label.hide();source[0]=0;return False
            return True
        tick();source[0]=GLib.timeout_add(16,tick)
    def cleanup(*_):
        if source[0]:GLib.source_remove(source[0]);source[0]=0
    overlay.connect('destroy',cleanup)
    return flash


def modern_system_gesture_pref():
    return modern_pref_path().parent/'system-gestures'


def modern_system_gesture_enabled():
    try:return modern_system_gesture_pref().read_text().strip()=='on'
    except OSError:return False


def modern_system_gesture_available():
    import gi
    if not os.environ.get('WAYLAND_DISPLAY') or not shutil.which('wlrctl') or not shutil.which('wtype'):
        return False
    try:
        import cairo
        gi.require_foreign('cairo')
        gi.require_version('GtkLayerShell','0.1')
        from gi.repository import GtkLayerShell
        return bool(GtkLayerShell.is_supported())
    except (ImportError,ValueError,RuntimeError,GLib.Error):return False


# BEGIN TABLETOS_NATIVE_GESTURES_V1
# Reuse the Aurora edge engine without constructing the Aurora Home window.
NATIVE_GESTURE_IDS=('chromium','chromium-browser','Chromium','org.chromium.Chromium',
                    'google-chrome','google-chrome-stable','Google-chrome','Google-chrome-stable',
                    'com.google.Chrome','firefox','firefox-esr','org.mozilla.firefox',
                    'brave-browser','brave-browser-stable','com.brave.Browser',
                    'Thunar','thunar','org.xfce.Thunar','org.gnome.Nautilus')
NATIVE_GESTURE_RESULTS=('ready','disabled','unsupported','start-failed','stopped','locked',
                        'busy','no-active','osk-unknown','osk-hidden','osk-hide-failed',
                        'osk-shown','osk-show-failed','overview-shortcut','overview-failed',
                        'shortcut-unavailable','back-shortcut','back-failed','escape','escape-failed',
                        'focus-changed','unknown')


def native_gesture_config():
    import os
    from pathlib import Path
    return Path(os.environ.get('XDG_CONFIG_HOME') or str(Path.home()/'.config'))


def native_gesture_enabled(config):
    # The reset-profile action removes old Aurora preferences. A separate
    # opt-out is deliberate and remains respected by future cumulative OTAs.
    return not (config/'tabletos'/'native-gestures-disabled').exists()


def native_gesture_allowed(config,performance):
    return bool(performance and native_gesture_enabled(config) and not native_home_allowed(config,performance))


def native_gesture_runtime():
    import os,stat
    from pathlib import Path
    raw=os.environ.get('XDG_RUNTIME_DIR')
    if not raw:return None
    p=Path(raw)
    try:
        s=p.lstat()
        if p.is_absolute() and p.resolve()==p and stat.S_ISDIR(s.st_mode) and s.st_uid==os.getuid() and not s.st_mode&0o022:return p
    except OSError:pass
    return None


def native_gesture_status(kind,value):
    import json,os,tempfile
    if kind not in ('service','menu','back','keyboard') or value not in NATIVE_GESTURE_RESULTS:return
    runtime=native_gesture_runtime()
    if runtime is None:return
    dest=runtime/('tabletos-native-gesture-'+kind+'.json')
    try:
        fd,tmp=tempfile.mkstemp(prefix='.native-gesture-',dir=runtime)
        try:
            with os.fdopen(fd,'w') as f:json.dump({'status':value},f);f.write('\n')
            os.replace(tmp,dest)
        finally:
            if os.path.exists(tmp):os.unlink(tmp)
    except OSError:pass


def native_gesture_zone(width,height):
    # Same logical geometry as the successful Forky 0.7.12+ edge policy.
    if width<=0 or height<=0:return None
    if width>height:return (min(8,width//20),22,True)
    return (max(0,(width-220)//2),22,False)


def native_gesture_swipe(direction,dx,dy,landscape=False):
    if direction=='menu':
        return dy<=(-28 if landscape else -55) and abs(dy)>=(1.15 if landscape else 1.5)*abs(dx)
    return direction=='back' and dx<=(-40 if landscape else -45) and abs(dx)>=(1.25 if landscape else 1.4)*abs(dy)


def native_gesture_overview_key(run):
    import ast
    # Respect the current user's configured shortcuts, never silently change
    # GSettings. Only emit known Phosh bindings, not arbitrary key strings.
    for setting,key in (('toggle-overview','s'),('toggle-application-view','a')):
        ok,out=run(['/usr/bin/gsettings','get','org.gnome.shell.keybindings',setting],1.2)
        if not ok:continue
        try:bindings=ast.literal_eval(out.removeprefix('@as ').strip())
        except (ValueError,SyntaxError):continue
        if isinstance(bindings,list) and any(isinstance(v,str) and v.casefold()=='<super>'+key for v in bindings):return key
    return None


def native_gesture_perform(direction,allowed,run,osk,hide_osk):
    # Every input action is fixed and is guarded against locked/unknown state.
    if not allowed():return 'locked'
    if direction=='keyboard':
        if not allowed():return 'locked'
        ok,_=run(['/usr/bin/busctl','--user','--auto-start=no','--timeout=2s','call','sm.puri.OSK0','/sm/puri/OSK0','sm.puri.OSK0','SetVisible','b','true'],2.3)
        return 'osk-shown' if ok else 'osk-show-failed'
    if direction not in ('menu','back'):return 'unknown'
    visible=osk()
    if visible is True:
        if not allowed():return 'locked'
        if not hide_osk():return 'osk-hide-failed'
        if direction=='back':return 'osk-hidden'
    elif visible is not False and direction=='back':return 'osk-unknown'
    active=['/usr/bin/wlrctl','toplevel','find','state:active']
    if not run(active,1.8)[0]:return 'no-active'
    if direction=='menu':
        key=native_gesture_overview_key(run)
        if not key:return 'shortcut-unavailable'
        if not allowed():return 'locked'
        # A Phosh shortcut toggles the overview. Don't issue it with no active
        # foreign toplevel (the home screen may already be visible).
        if not run(active,1.8)[0]:return 'no-active'
        if not allowed():return 'locked'
        ok,_=run(['/usr/bin/wtype','-M','logo','-k',key,'-m','logo'],1.8)
        return 'overview-shortcut' if ok else 'overview-failed'
    matched=active+['app_id:'+i for i in NATIVE_GESTURE_IDS]
    back=run(matched,1.8)[0]
    if not allowed():return 'locked'
    if osk() is not False:return 'osk-unknown'
    if not run(active,1.8)[0] or run(matched,1.8)[0]!=back:return 'focus-changed'
    if not allowed():return 'locked'
    if back:
        # wtype -M presses, -m releases; the previous code reversed them.
        ok,_=run(['/usr/bin/wtype','-M','alt','-k','Left','-m','alt'],1.8)
        return 'back-shortcut' if ok else 'back-failed'
    ok,_=run(['/usr/bin/wtype','-k','Escape'],1.8)
    return 'escape' if ok else 'escape-failed'


def native_gesture_action(direction,dead,unlocked,busy):
    import threading
    if direction not in ('menu','back','keyboard'):return
    if dead[0] or not unlocked[0]:native_gesture_status(direction,'locked');return
    if busy[0]:native_gesture_status(direction,'busy');return
    busy[0]=True
    def allowed():
        return not dead[0] and unlocked[0] and native_gesture_allowed(native_gesture_config(),True) and modern_session_unlocked()
    def worker():
        try:
            result=native_gesture_perform(direction,allowed,modern_short_command,modern_osk_visible,modern_hide_osk)
            native_gesture_status(direction,result)
        except Exception:native_gesture_status(direction,'unknown')
        finally:
            def done():busy[0]=False;return False
            GLib.idle_add(done)
    threading.Thread(target=worker,daemon=True).start()


def native_gesture_service():
    import fcntl,os,signal,stat
    from pathlib import Path
    if os.geteuid()==0:return 1
    perf=Path('/usr/lib/tabletos/performance/mode_manager.py').is_file()
    config=native_gesture_config()
    if not native_gesture_allowed(config,perf):return 0
    runtime=native_gesture_runtime()
    if runtime is None:return 1
    # A second launch from the settings UI or session autostart is harmless.
    lockfd=os.open(runtime/'tabletos-native-gestures.lock',os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW,0o600)
    try:
        s=os.fstat(lockfd)
        if not stat.S_ISREG(s.st_mode) or s.st_uid!=os.getuid():return 1
        try:fcntl.flock(lockfd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:return 0
        if not modern_system_gesture_available() or Gdk.Screen.get_default() is None:
            native_gesture_status('service','unsupported');return 1
        # Only the existing layer surfaces are created. No home GTK window,
        # widgets, catalog monitor, performance gauges or background browser.
        class ScreenOnly:
            def get_screen(self):return Gdk.Screen.get_default()
        try:stop=modern_start_system_gestures(ScreenOnly(),lambda *_:None,native=True)
        except Exception as err:
            native_gesture_status('service','start-failed');print('Native gestures:',type(err).__name__,file=sys.stderr);return 1
        native_gesture_status('service','ready')
        def quit_service():
            Gtk.main_quit();return False
        def check_pref():
            if not native_gesture_allowed(config,perf):return quit_service()
            return True
        timer=GLib.timeout_add_seconds(2,check_pref)
        signals=[GLib.unix_signal_add(GLib.PRIORITY_DEFAULT,sig,quit_service) for sig in (signal.SIGTERM,signal.SIGINT)]
        try:Gtk.main()
        finally:
            stop()
            for source in [timer]+signals:
                if GLib.MainContext.default().find_source_by_id(source):GLib.source_remove(source)
            native_gesture_status('service','stopped')
        return 0
    finally:os.close(lockfd)
# END TABLETOS_NATIVE_GESTURES_V1


def modern_focus_home(window):
    # Never close external applications or launch duplicate home windows.
    for dialog in Gtk.Window.list_toplevels():
        if isinstance(dialog,Gtk.Dialog) and dialog.get_transient_for() is window and dialog.get_visible():
            dialog.response(Gtk.ResponseType.CLOSE)
    window.present()


# AURORA_0614_WIDE_EDGE: adapt to the actual logical monitor geometry.
# AURORA_0618_LANDSCAPE_EDGE
# Use logical monitor dimensions; preserve the portrait target exactly.
def modern_bottom_zone(width,height):
    if width<=0 or height<=0:return None
    if width>height:return (max(12,width//20),22,True)
    return (max(0,(width-220)//2),22,False)


def modern_system_swipe(direction,dx,dy,landscape=False):
    if direction=='menu':
        return dy<=(-28 if landscape else -55) and abs(dy)>=(1.15 if landscape else 1.5)*abs(dx)
    return direction=='back' and dx<=-55 and abs(dx)>=1.5*abs(dy)


def modern_start_system_gestures(window, local_navigation, native=False):
    """Opt-in single-output Wayland layer surfaces, no root or /dev/input access.

    Phosh owns its native bar; our bottom target is immediately above it.
    On an unsupported compositor or unknown lock status the targets stay hidden.
    """
    import time, threading, cairo
    from gi.repository import GtkLayerShell as Layer
    display=Gdk.Display.get_default()
    if not modern_system_gesture_available() or not display or display.get_n_monitors()!=1:
        raise RuntimeError('Gesty systemowe: wymagane Wayland, pakiety gestow i jeden ekran.')
    bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
    surfaces=[]; dead=[False]; unlocked=[False]; busy=[False]; epoch=[0]; checking=[False]
    timers=[]; screen=window.get_screen()
    geometry_handlers=[];bottom=[None]; bottom_policy=[None]
    def update_bottom_geometry():
        if bottom[0] is None or display.get_n_monitors()!=1:return
        monitor=display.get_monitor(0)
        if monitor is None:return
        rect=monitor.get_geometry();policy=modern_bottom_zone(rect.width,rect.height)
        if native:policy=native_gesture_zone(rect.width,rect.height)
        if policy is None or policy==bottom_policy[0]:return
        margin,height,_landscape=policy;surface,area=bottom[0]
        Layer.set_margin(surface,Layer.Edge.LEFT,margin);Layer.set_margin(surface,Layer.Edge.RIGHT,margin)
        area.set_size_request(1,height);surface.set_size_request(1,height);surface.resize(1,height)
        bottom_policy[0]=policy
        if native:
            # Native mode uses the proven wide landscape strip on both suites.
            target=max(1,rect.width-2*margin)
            area.set_size_request(target,height);surface.set_size_request(target,height)
            surface.set_default_size(target,height);surface.resize(target,height)
    def show_if_safe():
        visible=not dead[0] and unlocked[0] and display.get_n_monitors()==1
        if visible:update_bottom_geometry()
        for surface in surfaces:
            if visible:surface.show_all()
            else:surface.hide()
    def lock_signal(_bus,_sender,_path,_interface,_signal,params):
        epoch[0]+=1
        unlocked[0]=params.unpack()==(False,)
        show_if_safe()
    subscription=bus.signal_subscribe('org.gnome.ScreenSaver','org.gnome.ScreenSaver','ActiveChanged','/org/gnome/ScreenSaver',None,Gio.DBusSignalFlags.NONE,lock_signal)
    def check_lock():
        if dead[0]:return False
        if checking[0]:return True
        checking[0]=True; generation=epoch[0]
        def done(connection,result):
            checking[0]=False
            if dead[0] or generation!=epoch[0]:return
            try:unlocked[0]=connection.call_finish(result).unpack()==(False,)
            except GLib.Error:unlocked[0]=False
            show_if_safe()
        bus.call('org.gnome.ScreenSaver','/org/gnome/ScreenSaver','org.gnome.ScreenSaver','GetActive',None,GLib.VariantType.new('(b)'),Gio.DBusCallFlags.NO_AUTO_START,600,None,done)
        return True
    def action(direction):
        if native:
            native_gesture_action(direction,dead,unlocked,busy);return
        if dead[0] or not unlocked[0] or busy[0]:return
        busy[0]=True
        def worker():
            result='none'
            try:
                if dead[0] or not modern_session_unlocked():return
                keyboard=modern_osk_visible()
                if direction=='menu':
                    if keyboard is True:modern_hide_osk()
                    if not dead[0] and modern_session_unlocked():
                        modern_short_command(['/usr/bin/wlrctl','toplevel','focus','title:TabletOS Aurora Home'])
                        result='home'
                    return
                if keyboard is True:
                    if not dead[0] and modern_session_unlocked():modern_hide_osk()
                    return
                if keyboard is not False:return
                if modern_short_command(['/usr/bin/wlrctl','toplevel','find','state:active','title:TabletOS Aurora Home'])[0]:
                    result='local-back';return
                if not modern_short_command(['/usr/bin/wlrctl','toplevel','find','state:active'])[0]:return
                browser=modern_short_command(['/usr/bin/wlrctl','toplevel','find','state:active','app_id:chromium','app_id:chromium-browser','app_id:firefox','app_id:firefox-esr','app_id:brave-browser','app_id:brave-browser-stable'])[0]
                choice=modern_gesture_choice(direction,keyboard,browser)
                if dead[0] or not modern_session_unlocked():return
                # If focus or OSK changed while deciding, prefer a no-op.
                if modern_osk_visible() is not False:return
                if choice=='browser-back':
                    if modern_short_command(['/usr/bin/wlrctl','toplevel','find','state:active','app_id:chromium','app_id:chromium-browser','app_id:firefox','app_id:firefox-esr','app_id:brave-browser','app_id:brave-browser-stable'])[0] and not dead[0] and modern_session_unlocked():
                        modern_short_command(['/usr/bin/wtype','-m','alt','-k','Left','-M','alt'])
                elif choice=='escape':modern_short_command(['/usr/bin/wtype','-k','Escape'])
            finally:
                def finish():
                    busy[0]=False
                    if not dead[0] and unlocked[0]:
                        if result=='home':local_navigation('menu',False)
                        elif result=='local-back':local_navigation('back',False)
                    return False
                GLib.idle_add(finish)
        threading.Thread(target=worker,daemon=True).start()
    def surface_for(direction):
        surface=Gtk.Window(type=Gtk.WindowType.TOPLEVEL);surface.set_decorated(False);surface.set_accept_focus(False)
        surface.set_app_paintable(True);visual=screen.get_rgba_visual()
        if visual is None:raise RuntimeError('Brak przezroczystego RGBA.')
        surface.set_visual(visual);surface.set_name('tabletos-gesture-edge')
        provider=Gtk.CssProvider();provider.load_from_data(b'#tabletos-gesture-edge, #tabletos-gesture-edge drawingarea, #tabletos-gesture-drawing {background-color: transparent; background-image: none; border: 0; box-shadow: none;}')
        surface.get_style_context().add_provider(provider,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        surface.gesture_css=provider
        Layer.init_for_window(surface);Layer.set_layer(surface,Layer.Layer.TOP);Layer.set_exclusive_zone(surface,0)
        Layer.set_keyboard_mode(surface,Layer.KeyboardMode.NONE)
        Layer.set_namespace(surface,'tabletos-gesture')
        if direction=='menu':
            for edge in (Layer.Edge.BOTTOM,Layer.Edge.LEFT,Layer.Edge.RIGHT):Layer.set_anchor(surface,edge,True)
            surface.set_default_size(1,22)
        else:
            for edge in (Layer.Edge.RIGHT,Layer.Edge.TOP,Layer.Edge.BOTTOM):Layer.set_anchor(surface,edge,True)
            Layer.set_margin(surface,Layer.Edge.TOP,72);Layer.set_margin(surface,Layer.Edge.BOTTOM,70);surface.set_default_size(22,120)
        area=Gtk.DrawingArea();area.set_size_request(1,22) if direction=='menu' else area.set_size_request(22,1)
        area.set_app_paintable(True)
        area.set_name('tabletos-gesture-drawing')
        area.get_style_context().add_provider(provider,Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        area.add_events(Gdk.EventMask.TOUCH_MASK);surface.add(area)
        if native and direction=='back':
            Layer.set_margin(surface,Layer.Edge.TOP,56);Layer.set_margin(surface,Layer.Edge.BOTTOM,96)
            surface.set_default_size(44,120);area.set_size_request(44,1)
        if direction=='menu':bottom[0]=(surface,area);update_bottom_geometry()
        state={'start':0.,'source':0,'valid':False,'y':0.}
        def draw(w,cr):
            cr.set_operator(cairo.OPERATOR_SOURCE);cr.set_source_rgba(0,0,0,0);cr.paint();cr.set_operator(cairo.OPERATOR_OVER)
            if not state['source']:return False
            t=min(1.,(time.monotonic()-state['start'])/.20);a=(1-t)*.85
            cr.set_source_rgba(.75,.88,1.,a);cr.set_line_width(2.5);cr.set_line_cap(cairo.LINE_CAP_ROUND)
            width,height=w.get_allocated_width(),w.get_allocated_height()
            if direction=='menu':
                x=max(12,min(width-12,state.get('x',width/2)));y=height-6-9*t;cr.move_to(x-7,y);cr.line_to(x,y-5);cr.line_to(x+7,y)
            else:
                x=width-5-8*t;y=max(12,min(height-12,state['y']));cr.move_to(x,y-7);cr.line_to(x-5,y);cr.line_to(x,y+7)
            cr.stroke();return False
        area.connect('draw',draw)
        def flash():
            if state['source']:GLib.source_remove(state['source'])
            state['start']=time.monotonic()
            def tick():
                if time.monotonic()-state['start']>=.20:
                    state['source']=0;area.queue_draw();return False
                area.queue_draw();return True
            state['source']=GLib.timeout_add(16,tick);area.queue_draw()
        drag=Gtk.GestureDrag.new(area);drag.set_touch_only(True);drag.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        def begin(_g,x,y):state['valid']=False;state['y']=y;state['x']=x
        def update(g,dx,dy):
            good=modern_system_swipe(direction,dx,dy,bool(bottom_policy[0] and bottom_policy[0][2]))
            if native:good=native_gesture_swipe(direction,dx,dy,bool(bottom_policy[0] and bottom_policy[0][2]))
            if good:state['valid']=True;g.set_state(Gtk.EventSequenceState.CLAIMED)
        def end(g,dx,dy):
            update(g,dx,dy)
            if state['valid'] and unlocked[0] and not dead[0]:flash();action(direction)
            state['valid']=False
        drag.connect('drag-begin',begin);drag.connect('drag-update',update);drag.connect('drag-end',end)
        def destroy(*_):
            if state['source']:GLib.source_remove(state['source']);state['source']=0
        surface.connect('destroy',destroy);surface.gesture_drag=drag
        # Forky already installs its original long press. Trixie gets the
        # same center-hold action in native mode, without altering Aurora.
        if native and direction=='menu' and not hasattr(surface,'gesture_hold'):
            hold=Gtk.GestureLongPress.new(area);hold.set_touch_only(True);hold.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
            def native_hold(g,x,y):
                width=area.get_allocated_width()
                if state['valid'] or not unlocked[0] or dead[0] or abs(x-width/2)>min(110,width/4):return
                state['valid']=False
                drag.set_state(Gtk.EventSequenceState.DENIED)
                g.set_state(Gtk.EventSequenceState.CLAIMED);action('keyboard')
            hold.connect('pressed',native_hold);surface.gesture_hold=hold
        surfaces.append(surface)
    def stop():
        if dead[0]:return
        dead[0]=True;unlocked[0]=False
        bus.signal_unsubscribe(subscription)
        for handler in geometry_handlers:screen.disconnect(handler)
        for timer in timers:GLib.source_remove(timer)
        for surface in surfaces:surface.destroy()
    try:
        surface_for('menu');surface_for('back')
        geometry_handlers.extend([screen.connect('size-changed',lambda *_:show_if_safe()),screen.connect('monitors-changed',lambda *_:show_if_safe())])
        timers.append(GLib.timeout_add_seconds(2,check_lock));check_lock()
    except Exception:
        stop();raise
    return stop


# AURORA_0612_CAMERA: explicit read-only enumeration and opt-in frame test.
MICROSOFT_URLS = {
    'teams': 'https://teams.microsoft.com/',
    'personal': 'https://onedrive.live.com/',
    'work': 'https://onedrive.cloud.microsoft/',
}


def modern_open_web(window, url):
    try:
        cmd = modern_browser_command(url, shutil.which)
        if not cmd: raise RuntimeError('Brak przegladarki')
        proc = Gio.Subprocess.new(cmd, Gio.SubprocessFlags.NONE)
        def done(child, result):
            try: child.wait_check_finish(result)
            except GLib.Error:
                if window.get_visible(): modern_error(window, 'Nie udalo sie uruchomic przegladarki.')
        proc.wait_check_async(None, done)
    except (OSError, ValueError, RuntimeError, GLib.Error) as err:
        modern_error(window, str(err))


def modern_onedrive_dialog(window):
    d=Gtk.Dialog(title='OneDrive', transient_for=window, flags=0)
    d.set_default_size(360,220); d.add_button('Anuluj',Gtk.ResponseType.CANCEL)
    box=d.get_content_area(); box.set_border_width(12); box.set_spacing(10)
    box.pack_start(Gtk.Label(label='Wybierz rodzaj konta Microsoft',wrap=True),False,False,0)
    for key,label in (('work','Konto sluzbowe / szkolne'),('personal','Konto osobiste')):
        b=Gtk.Button(label=label); b.set_size_request(-1,48)
        b.connect('clicked',lambda _,k=key:d.response(1 if k=='work' else 2))
        box.pack_start(b,False,False,0)
    d.modern_edge=modern_install_edge_drag(d,lambda action:modern_dialog_navigation(d,action))
    d.show_all(); response=d.run(); d.destroy()
    if response in (1,2): modern_open_web(window,MICROSOFT_URLS['work' if response==1 else 'personal'])


def modern_camera_node_names(root=None):
    import re, stat
    root=Path('/dev') if root is None else Path(root)
    result=[]
    for p in root.glob('video*'):
        if not re.fullmatch(r'video[0-9]+',p.name): continue
        try:
            if stat.S_ISCHR(p.stat().st_mode): result.append(p.name)
        except OSError: pass
    return sorted(result,key=lambda n:int(n[5:]))


def modern_camera_command(args, timeout=6):
    try:
        p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                         text=True,errors='replace',timeout=timeout,check=False)
        return p.returncode,p.stdout[-12000:]
    except (OSError,subprocess.SubprocessError) as err: return -1,str(err)


def modern_camera_report():
    import re
    lines=['TabletOS: camera / microphone diagnostic', 'Kernel: '+os.uname().release]
    nodes=modern_camera_node_names()
    lines.append('V4L2 capture candidates: '+(', '.join(nodes) or 'none'))
    try:
        ids=[p.name for p in Path('/sys/bus/acpi/devices').iterdir()
             if re.search(r'OVTI|OV56|OV26|HM2056|HIMX|INT347',p.name,re.I)]
    except OSError: ids=[]
    lines.append('ACPI sensor candidates: '+(', '.join(sorted(ids)) or 'none'))
    try:
        modules=[x.split()[0] for x in Path('/proc/modules').read_text().splitlines()
                 if re.search(r'atomisp|ov5648|ov2680|hm2056|uvcvideo|videodev',x,re.I)]
    except OSError: modules=[]
    lines.append('Relevant loaded modules: '+(', '.join(modules) or 'none'))
    for folder in (Path('/usr/lib/firmware'),Path('/usr/lib/firmware/intel')):
        if folder.is_dir():
            lines.append(str(folder)+': '+(', '.join(sorted(p.name for p in folder.glob('*shisp*'))) or 'no shisp match at this level'))
    v4l=shutil.which('v4l2-ctl')
    commands=[]
    if v4l:
        commands.append([v4l,'--list-devices'])
        commands.extend([v4l,'--device=/dev/'+n,'--info'] for n in nodes[:12])
    else: lines.append('v4l2-ctl unavailable (v4l-utils)')
    media=shutil.which('media-ctl')
    if media:
        commands.extend([media,'-d',str(p),'-p'] for p in sorted(Path('/dev').glob('media[0-9]*'))[:4])
    wpctl=shutil.which('wpctl')
    if wpctl: commands.append([wpctl,'status'])
    journal=shutil.which('journalctl')
    if journal: commands.append([journal,'-b','-k','--no-pager','-n','60','--grep=atomisp|ov5648|ov2680|hm2056|shisp|camera|uvcvideo'])
    for args in commands:
        rc,output=modern_camera_command(args,4)
        lines.append('\n$ '+' '.join(args)+'\nexit='+str(rc)+'\n'+output.strip())
    lines.append('\nNo camera frame requested. A video device alone does not establish a working camera.\nReview device names and identifiers before sharing.')
    return '\n'.join(lines)


def modern_camera_frame(node):
    if node not in modern_camera_node_names(): return -1,'Nie znaleziono urzadzenia kamery.'
    tool=shutil.which('v4l2-ctl')
    if not tool: return -1,'Brak v4l2-ctl.'
    # Explicit user action only; no saved photo or video.
    return modern_camera_command([tool,'--device=/dev/'+node,'--stream-mmap=3','--stream-count=1','--stream-to=/dev/null','--verbose'],10)


# AURORA_0613_WAKE_UI: preferences only; Mode Manager performs all actions.
# AURORA_0614_LOCKSCREEN_DIAGNOSTICS: read-only; do not fight Phosh lock policy.
def modern_phosh_rotation_support(version):
    import re
    match=re.match(r'^(?:\d+:)?(\d+)\.(\d+)\.(\d+)(?:[-+.]|$)',version.strip())
    if match is None:return None
    return tuple(map(int,match.groups())) >= (0,56,0)


def modern_rotation_report():
    lines=[]
    ok,version=modern_short_command(['/usr/bin/dpkg-query','-W','-f=${Version}','phosh'])
    supported=modern_phosh_rotation_support(version) if ok else None
    lines.append('Phosh: '+(version if ok else 'nieznana wersja'))
    if supported is False:lines.append('Starsza wersja Phosh: znane ograniczenie rotacji ekranu blokady.')
    elif supported is True:lines.append('Wersja zawiera obsluge rotacji blokady na tabletach; wymaga poprawnego wykrycia sprzetu.')
    else:lines.append('Obsluga rotacji blokady: niepotwierdzona.')
    for name,args in (
        ('Blokada obrotu',['/usr/bin/gsettings','get','org.gnome.settings-daemon.peripherals.touchscreen','orientation-lock']),
        ('Akcelerometr',['/usr/bin/busctl','--system','--auto-start=no','get-property','net.hadess.SensorProxy','/net/hadess/SensorProxy','net.hadess.SensorProxy','HasAccelerometer']),
        ('Orientacja',['/usr/bin/busctl','--system','--auto-start=no','get-property','net.hadess.SensorProxy','/net/hadess/SensorProxy','net.hadess.SensorProxy','AccelerometerOrientation']),
        ('Wyjscia Wayland',['/usr/bin/wlr-randr'])):
        ok,value=modern_short_command(args)
        lines.append(name+': '+(value[:2500] if ok else 'niedostepne'))
    return '\n'.join(lines)


def modern_rotation_dialog(window):
    import threading
    d=Gtk.Dialog(title='Orientacja ekranu blokady',transient_for=window,flags=0)
    d.set_default_size(520,420);d.add_button('Zamknij',Gtk.ResponseType.CLOSE)
    body=d.get_content_area();body.set_border_width(12);body.set_spacing(8)
    info=Gtk.Label(label='Raport tylko do odczytu. Nie zmieniamy PIN-u, Phosh ani ustawien obrotu.',wrap=True,xalign=0)
    body.pack_start(info,False,False,0)
    status=Gtk.TextView();status.set_editable(False);status.set_cursor_visible(False);status.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
    status.get_buffer().set_text('Sprawdzanie...')
    scroll=Gtk.ScrolledWindow();scroll.add(status);body.pack_start(scroll,True,True,0)
    copy=Gtk.Button(label='Kopiuj raport');copy.set_sensitive(False);body.pack_start(copy,False,False,0)
    alive=[True];report=['']
    def work():
        text=modern_rotation_report()
        def done():
            if alive[0]:
                report[0]=text;status.get_buffer().set_text(text);copy.set_sensitive(True)
            return False
        GLib.idle_add(done)
    copy.connect('clicked',lambda *_:Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(report[0],-1))
    d.connect('destroy',lambda *_:alive.__setitem__(0,False))
    d.modern_edge=modern_install_edge_drag(d,lambda action:modern_dialog_navigation(d,action))
    threading.Thread(target=work,daemon=True).start()
    d.show_all();d.run();d.destroy()


def modern_smart_wake_dialog(window):
    import json, tempfile, time
    prefs_file=modern_pref_path().with_name('smart-wake.json')
    try:
        data=json.loads(prefs_file.read_text())
    except (OSError,ValueError):data={}
    if not isinstance(data,dict):data={}
    d=Gtk.Dialog(title='Inteligentne wybudzanie',transient_for=window,flags=0)
    d.set_default_size(520,440);d.add_button('Zamknij',Gtk.ResponseType.CLOSE)
    body=d.get_content_area();body.set_spacing(12);body.set_border_width(12)
    intro=Gtk.Label(label='Eksperymentalne funkcje dla Miix. Nie pomijają PIN-u i nie zapobiegają uśpieniu procesora.',wrap=True,xalign=0)
    body.pack_start(intro,False,False,0)
    lift=Gtk.CheckButton(label='Podnieś tablet, aby zobaczyć zegar');lift.set_active(data.get('raise') is True)
    cover=Gtk.CheckButton(label='Smart Cover: blokuj przy zamknięciu');cover.set_active(data.get('cover') is True)
    for item in (lift,cover):item.set_size_request(-1,46);body.pack_start(item,False,False,0)
    note=Gtk.Label(label='Podniesienie: tylko gdy ekran jest wygaszony, a system nie jest uśpiony. Etui: wymagany sprzętowy czujnik SW_LID. Zegar gaśnie po około 12 s bez interakcji, jeśli stan blokady i bezczynności są potwierdzone.',wrap=True,xalign=0)
    body.pack_start(note,False,False,0)
    status=Gtk.Label(label='Oczekiwanie na Mode Manager…',wrap=True,xalign=0);status.set_selectable(True);body.pack_start(status,True,True,0)
    error=Gtk.Label(label='',wrap=True,xalign=0);body.pack_start(error,False,False,0)
    def save(*_):
        if '--smoke-test' in sys.argv:return
        temp=None
        try:
            prefs_file.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
            with tempfile.NamedTemporaryFile(mode='w',dir=prefs_file.parent,delete=False) as f:
                temp=Path(f.name);json.dump({'raise':lift.get_active(),'cover':cover.get_active()},f);f.write('\n')
            temp.replace(prefs_file);error.set_text('Ustawienia zapisane.')
        except OSError as exc:error.set_text(str(exc))
        finally:
            if temp is not None:temp.unlink(missing_ok=True)
    lift.connect('toggled',save);cover.connect('toggled',save)
    def refresh():
        try:
            runtime=os.environ.get('XDG_RUNTIME_DIR')
            if not runtime:raise OSError('runtime unavailable')
            p=Path(runtime)/'tabletos-smart-wake.json'
            if p.stat().st_uid!=os.getuid():raise OSError('unexpected file owner')
            state=json.loads(p.read_text())
            if not 0<=time.monotonic()-float(state['monotonic'])<=30:raise ValueError('stale status')
            lid=state.get('lid_closed');lid_text='zamknięte' if lid is True else 'otwarte' if lid is False else 'nieznany'
            sensor=state.get('sensor') or 'nie wykryto / nie przetestowano'
            status.set_text('Akcelerometr: '+str(sensor)+'\nCzujnik etui SW_LID: '+('wykryty' if state.get('lid_switch') else 'nie wykryto')+'\nEtui: '+lid_text+'\nTryb: '+str(state.get('state','—'))+'\nOstatnia akcja: '+str(state.get('last_action','—')))
        except (OSError,ValueError,TypeError,KeyError):
            status.set_text('Brak aktualnego raportu. Uruchom tablet ponownie po OTA. Jeśli problem pozostaje, sprawdź Health Check.')
        return True
    refresh();timer=GLib.timeout_add_seconds(2,refresh)
    d.connect('destroy',lambda *_:GLib.source_remove(timer))
    copy=Gtk.Button(label='Kopiuj diagnostykę');copy.connect('clicked',lambda *_:Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(status.get_text(),-1));body.pack_start(copy,False,False,0)
    rotation_diag=Gtk.Button(label='Orientacja ekranu blokady - diagnostyka');rotation_diag.connect('clicked',lambda *_:modern_rotation_dialog(d));body.pack_start(rotation_diag,False,False,0)
    d.modern_edge=modern_install_edge_drag(d,lambda action:modern_dialog_navigation(d,action))
    d.show_all();d.run();d.destroy()


def modern_camera_dialog(window):
    import threading
    d=Gtk.Dialog(title='Kamera i mikrofon - diagnostyka',transient_for=window,flags=0)
    d.set_default_size(590,480); d.add_button('Zamknij',Gtk.ResponseType.CLOSE)
    box=d.get_content_area(); box.set_border_width(10); box.set_spacing(8)
    status=Gtk.Label(label='Raport lokalny. Test klatki wlacza kamere na chwile; nic nie zapisuje.',wrap=True,xalign=0)
    box.pack_start(status,False,False,0)
    refresh=Gtk.Button(label='Sprawdz sprzet'); refresh.set_size_request(-1,46);box.pack_start(refresh,False,False,0)
    row=modern_box(False,6); selected=Gtk.ComboBoxText()
    for node in modern_camera_node_names():selected.append_text(node)
    selected.set_active(0);row.pack_start(selected,True,True,0)
    frame=Gtk.Button(label='Test jednej klatki');frame.set_sensitive(selected.get_active_text() is not None)
    row.pack_end(frame,False,False,0);box.pack_start(row,False,False,0)
    scroll=Gtk.ScrolledWindow();scroll.set_policy(Gtk.PolicyType.AUTOMATIC,Gtk.PolicyType.AUTOMATIC)
    output=Gtk.TextView();output.set_editable(False);output.set_monospace(True);output.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
    scroll.add(output);box.pack_start(scroll,True,True,0)
    copy=Gtk.Button(label='Kopiuj raport');box.pack_start(copy,False,False,0)
    copy.connect('clicked',lambda *_:Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(output.get_buffer().get_text(output.get_buffer().get_start_iter(),output.get_buffer().get_end_iter(),True),-1))
    alive=[True]; busy=[False]
    def run(job):
        if busy[0]:return
        busy[0]=True;refresh.set_sensitive(False);frame.set_sensitive(False);status.set_text('Sprawdzanie...')
        def worker():
            try: result=job()
            except Exception as err: result='Diagnostic error: '+str(err)
            def done():
                if not alive[0]:return False
                output.get_buffer().set_text(result)
                busy[0]=False;refresh.set_sensitive(True);frame.set_sensitive(selected.get_active_text() is not None)
                status.set_text('Gotowe. Skopiuj raport. Przed wyslaniem sprawdz identyfikatory.');return False
            GLib.idle_add(done)
        threading.Thread(target=worker,daemon=True).start()
    refresh.connect('clicked',lambda *_:run(modern_camera_report))
    def test_frame(*_):
        node=selected.get_active_text()
        if not node:return
        def test():
            rc,details=modern_camera_frame(node)
            return 'Explicit frame test /dev/'+node+'\nexit='+str(rc)+'\n'+details+'\nNo file saved. Exit 0 is not a Teams compatibility test.'
        run(test)
    frame.connect('clicked',test_frame)
    d.connect('destroy',lambda *_:alive.__setitem__(0,False))
    d.modern_edge=modern_install_edge_drag(d,lambda action:modern_dialog_navigation(d,action))
    d.show_all();d.run();d.destroy()


def modern_tube_entries(data):
    import re
    result=[]
    entries=data.get('entries') if isinstance(data,dict) else None
    for item in entries[:12] if isinstance(entries,list) else []:
        if not isinstance(item,dict): continue
        video=item.get('id'); title=item.get('title')
        if isinstance(video,str) and re.fullmatch(r'[A-Za-z0-9_-]{11}',video) and isinstance(title,str):
            result.append((video,title[:180]))
    return result


# AURORA_0614_TUBE_PLAYBACK: bounded resolution, explicit runtime, local diagnostics.
def modern_tube_version_ok(version):
    import re
    match=re.match(r'^(\d{4})\.(\d{1,2})\.(\d{1,2})(?:\D|$)',version.strip())
    return bool(match and tuple(map(int,match.groups())) >= (2025,11,12))


# BEGIN TABLETOS_AURORATUBE_AV_V1
TUBE_DECODERS = ('copy','software','auto')
TUBE_AUDIO = ('auto','pipewire','pulse','alsa')


def modern_tube_format(quality):
    # Prefer H.264 + AAC; every fallback contains an audio stream. Never
    # request a video-only format or an unbounded high-resolution stream.
    if quality not in (480,720):raise ValueError('Unsupported quality')
    avc=f'[height<={quality}][vcodec^=avc1]'
    low='[height<=480]'
    return (f'bv{avc}+ba[acodec^=mp4a]/b{avc}[acodec^=mp4a]/'
            f'bv{avc}+ba/b{avc}[acodec!=none]/'
            f'bv{low}+ba/b{low}[acodec!=none]')


def modern_tube_av_args(quality,decoder='copy',audio='auto'):
    if quality not in (480,720) or decoder not in TUBE_DECODERS or audio not in TUBE_AUDIO:
        raise ValueError('Unsupported playback mode')
    if decoder=='software':quality=min(480,quality)
    hwdec={'copy':'vaapi-copy','software':'no','auto':'auto-safe'}[decoder]
    # Use the simple OpenGL VO on the old Intel GPU. The copy path keeps
    # hardware decode but avoids direct VA-API surface interop with the VO.
    opts=['--vo=gpu','--gpu-api=opengl','--hwdec='+hwdec,'--hwdec-codecs=h264',
          '--aid=auto','--mute=no','--volume=70','--audio-channels=stereo',
          '--audio-fallback-to-null=no']
    if audio!='auto':opts.append('--ao='+audio)
    return quality,opts


def modern_tube_player_args(mpv,tool,qjs,video,quality=720,decoder='copy',audio='auto'):
    import re
    if not re.fullmatch(r'[A-Za-z0-9_-]{11}',video):raise ValueError('Invalid YouTube video ID')
    if not all((mpv,tool,qjs)):raise ValueError('Missing playback dependencies')
    if any(c in str(p) for p in (tool,qjs) for c in (',','\n','\r','=')):
        raise ValueError('Unsupported executable path')
    quality,opts=modern_tube_av_args(quality,decoder,audio)
    return [mpv,'--no-config','--no-input-terminal',
            '--msg-level=all=warn,cplayer=info,ao=info,vd=info,vo=info',*opts,
            '--force-window=yes','--ytdl=yes',
            '--script-opts=ytdl_hook-ytdl_path='+str(tool),
            '--ytdl-raw-options=ignore-config=,js-runtimes=quickjs:'+str(qjs)+',remote-components=ejs:github,socket-timeout=12,retries=1',
            '--ytdl-format='+modern_tube_format(quality),'--','https://www.youtube.com/watch?v='+video]
# END TABLETOS_AURORATUBE_AV_V1


def modern_tube_error(text):
    import re
    # Keep useful messages; redact URLs (which may contain signed stream tokens).
    text=re.sub(r'https?://\S+','[URL]',str(text),flags=re.I)
    text=re.sub(r'\x1b\[[0-?]*[ -/]*[@-~]','',text)
    return ''.join(c for c in text if c in '\n\t' or ord(c)>=32)[-2400:].strip()


def modern_tube_thumb_url(video):
    import re
    if not re.fullmatch(r'[A-Za-z0-9_-]{11}',video):raise ValueError('Invalid YouTube video ID')
    return 'https://i.ytimg.com/vi/'+video+'/default.jpg'


def modern_tube_thumbnail(video):
    import urllib.request,urllib.parse
    try:
        with urllib.request.urlopen(modern_tube_thumb_url(video),timeout=4) as response:
            u=urllib.parse.urlsplit(response.geturl())
            if u.scheme!='https' or u.hostname!='i.ytimg.com':return None
            if response.headers.get_content_type()!='image/jpeg':return None
            data=response.read(98305)
        return data if 0<len(data)<=98304 else None
    except (OSError,ValueError):return None


def modern_tube_dialog(window):
    import threading
    from concurrent.futures import ThreadPoolExecutor
    from gi.repository import GdkPixbuf, Pango
    d=Gtk.Dialog(title='AuroraTube',transient_for=window,flags=0)
    d.set_default_size(580,460);d.add_button('Zamknij',Gtk.ResponseType.CLOSE)
    box=d.get_content_area();box.set_spacing(8);box.set_border_width(10)
    query=Gtk.SearchEntry();query.set_placeholder_text('Szukaj filmu na YouTube');query.set_width_chars(12)
    go=Gtk.Button(label='Szukaj');row=modern_box(False,6);row.pack_start(query,True,True,0);row.pack_end(go,False,False,0);box.pack_start(row,False,False,0)
    quality=Gtk.ComboBoxText();quality.append('720','Auto / max 720p');quality.append('480','Max 480p');quality.set_active_id('720')
    box.pack_start(quality,False,False,0)
    # Per-playback controls, no global audio or graphics changes.
    decoder=Gtk.ComboBoxText()
    for key,label in (('copy','VA-API Copy (zalecany Miix)'),('software','Programowy (maks. 480p)'),('auto','Auto GPU (diagnostyka)')):decoder.append(key,label)
    decoder.set_active_id('copy');box.pack_start(decoder,False,False,0)
    audio=Gtk.ComboBoxText()
    for key,label in (('auto','Dzwiek: domyslne wyjscie'),('pipewire','Dzwiek: PipeWire'),('pulse','Dzwiek: PulseAudio'),('alsa','Dzwiek: ALSA')):audio.append(key,label)
    audio.set_active_id('auto');box.pack_start(audio,False,False,0)
    status=Gtk.Label(label='MPV: VA-API Copy, H.264 do 720p. Zielony obraz? Wybierz tryb programowy. Brak dzwieku? Sprawdz wyjscie w Phosh lub zmien backend audio. EJS pobierany w razie potrzeby.',xalign=0,wrap=True);status.set_max_width_chars(50);box.pack_start(status,False,False,0)
    buttons=modern_box(False,6)
    install=Gtk.Button(label='Napraw silnik');buttons.pack_start(install,True,True,0)
    browser=Gtk.Button(label='YouTube w WWW');buttons.pack_start(browser,True,True,0)
    copy=Gtk.Button(label='Kopiuj log');copy.set_sensitive(False);buttons.pack_start(copy,True,True,0);box.pack_start(buttons,False,False,0)
    scroll=Gtk.ScrolledWindow();scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
    results=Gtk.ListBox();results.set_selection_mode(Gtk.SelectionMode.NONE);scroll.add(results);box.pack_start(scroll,True,True,0)
    alive=[True];busy=[False];playing=[False];generation=[0];last_video=[None];last_error=['']
    def message(text,details=''):
        if not alive[0]:return
        status.set_text(text);last_error[0]=modern_tube_error(details);copy.set_sensitive(bool(last_error[0]))
    copy.connect('clicked',lambda *_:Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(last_error[0],-1))
    def update_engine(*_):
        try:
            if shutil.which('kgx'):subprocess.Popen(['kgx','-e','/usr/bin/tabletos-update-terminal tube-deps'])
            elif shutil.which('x-terminal-emulator'):subprocess.Popen(['x-terminal-emulator','-e','/usr/bin/tabletos-update-terminal','tube-deps'])
            else:message('Brak terminala. Uzyj Centrum aktualizacji > Napraw AuroraTube.')
        except OSError as err:message('Nie mozna uruchomic instalatora.',str(err))
    install.connect('clicked',update_engine)
    def web_youtube(*_):
        try:
            url='https://www.youtube.com/watch?v='+last_video[0] if last_video[0] else 'https://www.youtube.com/'
            cmd=modern_browser_command(url,shutil.which)
            if not cmd:raise RuntimeError('Brak przegladarki')
            subprocess.Popen(cmd);d.response(Gtk.ResponseType.CLOSE)
        except (OSError,ValueError,RuntimeError) as err:message('Nie mozna otworzyc YouTube.',str(err))
    browser.connect('clicked',web_youtube)
    if not shutil.which('yt-dlp') or not shutil.which('qjs'):
        message('Aby uruchomic MPV: Napraw silnik (yt-dlp + QuickJS).')
    def play(_b,video):
        if playing[0]:return
        last_video[0]=video
        mpv,tool,qjs=(shutil.which(n) for n in ('mpv','yt-dlp','qjs'))
        if not all((mpv,tool,qjs)):
            message('Brak MPV, yt-dlp lub QuickJS. Wybierz Napraw silnik.');return
        chosen=int(quality.get_active_id() or '720');mode=decoder.get_active_id() or 'copy';ao=audio.get_active_id() or 'auto'
        if mode=='software':chosen=min(480,chosen)
        playing[0]=True
        message('Uruchamianie MPV, maks. '+str(chosen)+'p / '+mode+' / audio '+ao+'...')
        def worker():
            detail='';hint='Odtwarzanie zakonczone.'
            try:
                version=subprocess.run([tool,'--version'],capture_output=True,text=True,timeout=12,check=True).stdout.strip()
                if not modern_tube_version_ok(version):
                    raise RuntimeError('Nieaktualny yt-dlp '+version+'; wybierz Napraw silnik.')
                args=modern_tube_player_args(mpv,tool,qjs,video,chosen,mode,ao)
                with subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT) as proc:
                    tail=b''
                    while True:
                        chunk=proc.stdout.read(4096)
                        if not chunk:break
                        tail=(tail+chunk)[-8192:]
                    rc=proc.wait()
                # Keep the bounded, URL-redacted log even after a normal exit:
                # silent audio or green video may not produce a nonzero exit.
                detail='yt-dlp '+version+'; MPV exit '+str(rc)+'; '+mode+'; audio '+ao+'\n'+tail.decode('utf-8','replace')
                if rc:
                    hint='MPV kod '+str(rc)+'. Sprobuj innego trybu wideo/audio lub Napraw silnik.'
                else:
                    hint='Odtwarzanie zakonczone. W razie problemow wybierz inny tryb i Kopiuj log.'
            except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
                hint='Nie mozna uruchomic odtwarzania. Wybierz Napraw silnik lub YouTube w WWW.';detail=str(exc)
            def done():
                playing[0]=False;message(hint,detail);return False
            GLib.idle_add(done)
        threading.Thread(target=worker,daemon=True).start()
    def search(*_):
        q=query.get_text().strip()[:200]
        if not q or busy[0]:return
        tool=shutil.which('yt-dlp')
        if not tool:message('Najpierw wybierz Napraw silnik.');return
        busy[0]=True;go.set_sensitive(False);generation[0]+=1;token=generation[0];message('Wyszukiwanie...')
        def worker():
            try:
                r=subprocess.run([tool,'--ignore-config','--flat-playlist','--dump-single-json','--playlist-end','12','--socket-timeout','8','--retries','1','--','ytsearch12:'+q],capture_output=True,text=True,timeout=45,check=True)
                if len(r.stdout)>4*1024*1024:raise ValueError('Za duza odpowiedz')
                entries=modern_tube_entries(json.loads(r.stdout));error='';detail=''
            except (OSError,ValueError,subprocess.SubprocessError) as exc:
                entries=[];error='Wyszukiwanie niedostepne. Sprawdz siec lub Napraw silnik.';detail=getattr(exc,'stderr',None) or str(exc)
            def done():
                if not alive[0] or generation[0]!=token:return False
                busy[0]=False;go.set_sensitive(True)
                for child in results.get_children():results.remove(child)
                images=[]
                for vid,title in entries:
                    b=Gtk.Button();line=modern_box(False,8)
                    image=Gtk.Image.new_from_icon_name('video-x-generic-symbolic',Gtk.IconSize.DIALOG);image.set_size_request(96,72)
                    label=Gtk.Label(label=title,xalign=0,wrap=True);label.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR);label.set_max_width_chars(32)
                    line.pack_start(image,False,False,0);line.pack_start(label,True,True,0);b.add(line);b.set_size_request(-1,76);b.connect('clicked',play,vid);results.add(b);images.append((vid,image))
                results.show_all();message(error or ('Wyniki: '+str(len(entries))),detail)
                if images:
                    def thumbnails():
                        def one(item):
                            vid,image=item
                            if not alive[0] or generation[0]!=token:return
                            data=modern_tube_thumbnail(vid)
                            if not data:return
                            def apply():
                                if alive[0] and generation[0]==token:
                                    try:
                                        loader=GdkPixbuf.PixbufLoader.new_with_type('jpeg');loader.set_size(96,72);loader.write(data);loader.close();image.set_from_pixbuf(loader.get_pixbuf())
                                    except GLib.Error:pass
                                return False
                            GLib.idle_add(apply)
                        with ThreadPoolExecutor(max_workers=2) as pool:list(pool.map(one,images))
                    threading.Thread(target=thumbnails,daemon=True).start()
                return False
            GLib.idle_add(done)
        threading.Thread(target=worker,daemon=True).start()
    query.connect('activate',search);go.connect('clicked',search)
    d.connect('destroy',lambda *_:alive.__setitem__(0,False))
    d.modern_edge=modern_install_edge_drag(d,lambda action:modern_dialog_navigation(d,action))
    d.show_all()
    if '--home' in sys.argv:d.maximize()
    d.run();d.destroy()


# AURORA_0614_BRAVE_UI: launch the native browser, or ask before opening the installer.
def modern_brave_command(which,wayland=False):
    browser=which('brave-browser') or which('brave-browser-stable')
    if not browser:return None
    return [browser]+(['--ozone-platform=wayland'] if wayland else [])+['--disable-background-mode','https://www.google.com/']


def modern_try_brave(window):
    cmd=modern_brave_command(shutil.which,bool(os.environ.get('WAYLAND_DISPLAY')))
    if cmd:
        try:subprocess.Popen(cmd)
        except OSError as err:modern_error(window,str(err))
        return
    d=Gtk.MessageDialog(transient_for=window,flags=0,message_type=Gtk.MessageType.INFO,buttons=Gtk.ButtonsType.NONE,text='Brave nie jest jeszcze zainstalowana.')
    d.format_secondary_text('Opcjonalna przegladarka z oficjalnego repozytorium Brave. Instalator pokaze plan APT i poprosi o potwierdzenie. Chromium i Firefox pozostana zainstalowane.')
    d.add_button('Anuluj',Gtk.ResponseType.CANCEL);d.add_button('Zainstaluj Brave',Gtk.ResponseType.OK)
    response=d.run();d.destroy()
    if response!=Gtk.ResponseType.OK:return
    try:
        if shutil.which('kgx'):subprocess.Popen(['kgx','-e','/usr/bin/tabletos-update-terminal brave-install'])
        elif shutil.which('x-terminal-emulator'):subprocess.Popen(['x-terminal-emulator','-e','/usr/bin/tabletos-update-terminal','brave-install'])
        else:modern_error(window,'Brak terminala. Uzyj sudo tabletos-update brave-install.')
    except OSError as err:modern_error(window,str(err))


def create_modern_window():
    from gi.repository import GdkPixbuf, Pango
    window = Gtk.Window(title='TabletOS • Modern UI')
    home = '--home' in sys.argv
    if home: window.set_title('TabletOS Aurora Home')
    window.set_default_size(1248, 736)
    if home:
        display=Gdk.Display.get_default()
        monitor=(display.get_primary_monitor() or (display.get_monitor(0) if display.get_n_monitors() else None)) if display else None
        if monitor:
            rect=monitor.get_geometry(); window.set_default_size(min(1248,rect.width),min(736,rect.height))
    if '--portrait-test' in sys.argv: window.set_default_size(760, 960)
    window.set_name('tabletos-modern')
    Gtk.Settings.get_default().set_property('gtk-application-prefer-dark-theme', True)
    window.connect('destroy', Gtk.main_quit)
    css = Gtk.CssProvider()
    css_errors = []
    css.connect('parsing-error', lambda _provider, _section, error: css_errors.append(str(error)))
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    theme = [modern_read_theme()]
    # Use real local SVG files; some GTK3 loaders do not paint data: URLs.
    # The per-window temporary directory is private and is removed on close.
    import tempfile, re
    wallpaper_dir=tempfile.TemporaryDirectory(prefix='tabletos-wallpaper-')
    window.connect('destroy',lambda *_:wallpaper_dir.cleanup())
    def apply_theme(key):
        data=modern_theme_css(key)
        if key!='lite':
            target=Path(wallpaper_dir.name)/(key+'.svg')
            if not target.exists(): target.write_text(modern_wallpaper_svg(key),encoding='utf-8')
            data=re.sub(r'data:image/svg\+xml;base64,[A-Za-z0-9+/=]+',target.as_uri(),data)
        css.load_from_data(data.encode())
    apply_theme(theme[0])
    header = Gtk.HeaderBar(show_close_button=not home)
    brand = modern_label('▦  TabletOS', 'section'); header.pack_start(brand)
    top_status = modern_label('TabletOS '+modern_image_version(), 'muted'); header.pack_end(top_status)
    menu = Gtk.MenuButton(); menu.add(Gtk.Image.new_from_icon_name('open-menu-symbolic', Gtk.IconSize.BUTTON)); menu.set_tooltip_text('Wygląd i ustawienia')
    pop = Gtk.Popover.new(menu); options = modern_box(spacing=8); options.set_border_width(14); pop.add(options); menu.set_popover(pop); header.pack_end(menu)
    header.set_name('tabletos-modern-header')
    if not home: window.set_titlebar(header)
    startup = Gtk.ToggleButton(label='Autostart'); startup.set_active(not PREF.exists())
    def startup_changed(b):
        try:
            if b.get_active(): PREF.unlink(missing_ok=True)
            else: PREF.parent.mkdir(parents=True, exist_ok=True); PREF.touch()
        except OSError as err: modern_error(window, str(err))
    startup.connect('toggled', startup_changed); options.pack_start(startup, False, False, 0)
    mode_row=modern_box(False,5)
    mode_label=modern_label('Tryb urządzenia','muted'); mode_row.pack_start(mode_label,True,True,0)
    mode_chooser=Gtk.ComboBoxText()
    for key,label in (('auto','Auto'),('laptop','Laptop'),('tablet','Tablet')): mode_chooser.append(key,label)
    initial=modern_mode_state()
    requested=(initial or {}).get('requested')
    if requested not in ('auto','laptop','tablet'):
        try: requested=(modern_pref_path().parent/'device-mode').read_text().strip()
        except OSError: requested='auto'
    mode_chooser.set_active_id(requested if requested in ('auto','laptop','tablet') else 'auto')
    def mode_command(*args):
        if '--smoke-test' in sys.argv: return
        if shutil.which('tabletos-mode'):
            try:
                child=Gio.Subprocess.new(['tabletos-mode',*args],Gio.SubprocessFlags.STDOUT_PIPE | Gio.SubprocessFlags.STDERR_MERGE)
                def completed(proc,res):
                    try:
                        _ok,out,_err=proc.communicate_utf8_finish(res)
                        if not proc.get_successful():mode_status.set_text('Ustawienie niedostępne — sprawdź Health Check')
                    except GLib.Error:mode_status.set_text('Nie udało się wykonać zmiany')
                child.communicate_utf8_async(None,None,completed)
            except GLib.Error as err:mode_status.set_text(str(err)[:160])
        else: modern_error(window,'Mode Manager niedostępny')
    mode_chooser.connect('changed',lambda b:mode_command('--set',b.get_active_id()) if b.get_active_id() else None)
    mode_row.pack_end(mode_chooser,False,False,0); options.pack_start(mode_row,False,False,0)
    mode_status=modern_label('Auto • oczekiwanie na wykrycie','muted');options.pack_start(mode_status,False,False,0)
    rotation=Gtk.Button(label='Blokuj / odblokuj obrót');rotation.connect('clicked',lambda *_:mode_command('--toggle-rotation'));options.pack_start(rotation,False,False,0)
    flip=Gtk.Button(label='Obróć ekran laptopa o 180°');flip.connect('clicked',lambda *_:mode_command('--flip-landscape'));options.pack_start(flip,False,False,0)
    osk=Gtk.Button(label='Pokaż klawiaturę');osk.connect('clicked',lambda *_:(pop.popdown(),mode_command('--keyboard','show')));options.pack_start(osk,False,False,0)
    hide_osk=Gtk.Button(label='Ukryj klawiaturę');hide_osk.connect('clicked',lambda *_:mode_command('--keyboard','hide'));options.pack_start(hide_osk,False,False,0)
    classic_diag=Gtk.Button(label='Klasyczna diagnostyka');classic_diag.connect('clicked',lambda *_:(pop.popdown(),diagnostics(window)));options.pack_start(classic_diag,False,False,0)
    wake_settings=Gtk.Button(label='Inteligentne wybudzanie');wake_settings.connect('clicked',lambda *_:(pop.popdown(),modern_smart_wake_dialog(window)));options.pack_start(wake_settings,False,False,0)
    camera=Gtk.Button(label='Kamera i mikrofon - diagnostyka');camera.connect('clicked',lambda *_:(pop.popdown(),modern_camera_dialog(window)));options.pack_start(camera,False,False,0)
    tube_button=Gtk.Button(label='AuroraTube'); tube_button.connect('clicked',lambda *_:(pop.popdown(),modern_tube_dialog(window))); options.pack_start(tube_button,False,False,0)
    system_gestures=Gtk.CheckButton(label='Gesty systemowe (beta)')
    system_gestures.set_tooltip_text('Niewidoczne strefy dotyku Wayland. Wylacz, jesli koliduja z aplikacjami. Wymaga pakietow z Aktualizacji i jednego ekranu.')
    if home: options.pack_start(system_gestures,False,False,0)
    brave_button=Gtk.Button(label='Brave: otworz / zainstaluj'); brave_button.connect('clicked',lambda *_:(pop.popdown(),modern_try_brave(window))); options.pack_start(brave_button,False,False,0)
    full = Gtk.ToggleButton(label='Pełny ekran'); options.pack_start(full, False, False, 0)
    chooser = Gtk.ComboBoxText()
    for key, data in MODERN_THEMES.items(): chooser.append(key, data[0])
    chooser.set_active_id(theme[0]); chooser.set_tooltip_text('Motyw ekranu głównego')
    def change_theme(b):
        key = b.get_active_id()
        if key not in MODERN_THEMES: return
        theme[0] = key; apply_theme(key)
        refresh()
        try: modern_save_theme(key)
        except OSError as err: print('Cannot save theme:', err, file=sys.stderr)
    chooser.connect('changed', change_theme); options.pack_start(modern_label('Motyw ekranu'), False, False, 0); options.pack_start(chooser, False, False, 0); options.show_all()
    page = modern_box(spacing=10)
    page.set_margin_start(22); page.set_margin_end(22); page.set_margin_top(9); page.set_margin_bottom(10)
    if home: page.pack_start(header,False,False,0)
    middle = modern_box(False, 20); page.pack_start(middle,True,True,0)
    side = modern_box(spacing=15); side.set_size_request(320,-1)
    middle.pack_start(side, False, False, 0)
    clocks = modern_box(spacing=1)
    clock = modern_label(style='clock'); date = modern_label(style='date')
    status = modern_label(style='muted'); clocks.pack_start(clock, False, False, 0); clocks.pack_start(date, False, False, 0); clocks.pack_start(status, False, False, 5)
    side.pack_start(clocks, False, False, 0)
    # Offline device status widget in place of fabricated weather readings.
    connection = modern_box(spacing=5, style='modern-card')
    connection.pack_start(modern_label('Łączność i zasilanie', 'section'), False, False, 0)
    connection_value = modern_label('Sprawdzanie…', 'connection-value')
    battery_value = modern_label('—', 'muted')
    connection.pack_start(connection_value, False, False, 0)
    connection.pack_start(battery_value, False, False, 0)
    side.pack_start(connection, False, False, 0)
    meters = modern_box(spacing=10, style='modern-card'); meters.pack_start(modern_label('Wydajność systemu', 'section'), False, False, 0)
    ring_row = modern_box(False, 5); meters.pack_start(ring_row, False, False, 0)
    metrics = {}; rings = {}; ring_cache = {}
    def svg_pixbuf(data, width, height):
        loader = GdkPixbuf.PixbufLoader.new_with_type('svg'); loader.set_size(width,height)
        loader.write(data.encode()); loader.close(); return loader.get_pixbuf()
    for key, title, color in (('cpu','CPU','#39d98a'),('ram','RAM','#29b7ff'),('zram','ZRAM','#b384f5')):
        column = modern_box(spacing=1); column.set_halign(Gtk.Align.CENTER)
        img = Gtk.Image(); detail = modern_label('—','muted'); detail.set_xalign(.5)
        title_label = modern_label(title,'section'); title_label.set_xalign(.5)
        column.pack_start(img, False, False, 0); column.pack_start(title_label, False, False, 0); column.pack_start(detail, False, False, 0)
        ring_row.pack_start(column, True, True, 0); rings[key] = (img,detail,color)
    side.pack_start(meters, False, False, 0)
    storage = modern_box(spacing=9, style='modern-card'); storage.pack_start(modern_label('Magazyn danych', 'section'), False, False, 0)
    row = modern_box(False, 4); left = modern_label('System (ext4)', 'muted'); val = modern_label('—', 'metric')
    row.pack_start(left, True, True, 0); row.pack_end(val, False, False, 0); storage.pack_start(row, False, False, 0)
    bar = Gtk.ProgressBar(); storage.pack_start(bar, False, False, 0); metrics['disk'] = (val,bar)
    side.pack_start(storage, False, False, 0)
    right = modern_box(spacing=7); middle.pack_start(right, True, True, 0)
    tools = modern_box(False, 8); tools.set_no_show_all(True); right.pack_start(tools, False, False, 0)
    search_button = Gtk.ToggleButton(); search_button.add(Gtk.Image.new_from_icon_name('system-search-symbolic', Gtk.IconSize.BUTTON)); search_button.set_tooltip_text('Szukaj aplikacji'); header.pack_end(search_button)
    search = Gtk.SearchEntry(); search.set_placeholder_text('Szukaj aplikacji…'); tools.pack_start(search, True, True, 0)
    category = Gtk.ComboBoxText()
    for item in MODERN_CATEGORIES: category.append_text(item)
    category.set_active(0); tools.pack_end(category, False, False, 0)
    def toggle_search(b):
        tools.set_visible(b.get_active())
        if b.get_active(): search.grab_focus()
        else: search.set_text(''); category.set_active(0)
    search_button.connect('toggled', toggle_search)
    scroll = Gtk.ScrolledWindow(); scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC); right.pack_start(scroll, True, True, 0)
    grid = Gtk.FlowBox(); grid.set_selection_mode(Gtk.SelectionMode.NONE); grid.set_homogeneous(True)
    grid.set_min_children_per_line(2); grid.set_max_children_per_line(6); grid.set_row_spacing(8); grid.set_column_spacing(8); grid.set_valign(Gtk.Align.START)
    scroll.add(grid)
    cache = {}
    catalog_smoke='--smoke-test' in sys.argv
    catalog_state=[modern_catalog_reconcile(modern_catalog_state(),{}) if catalog_smoke else modern_catalog_load(modern_catalog_file())]
    def picture(app_id, size):
        key = (app_id, size)
        if key not in cache:
            if app_id.startswith('desktop:'):
                pixbuf=None
                try:
                    icon=MODERN_NATIVE[app_id].get_icon()
                    info=Gtk.IconTheme.get_default().lookup_by_gicon(icon,size,Gtk.IconLookupFlags.FORCE_SIZE) if icon else None
                    if info is not None:pixbuf=info.load_icon()
                except (GLib.Error,ValueError,RuntimeError,KeyError,AttributeError):pass
                if pixbuf is None:pixbuf=svg_pixbuf(modern_svg('apps'),size,size)
                if pixbuf.get_width()!=size or pixbuf.get_height()!=size:
                    w,h=pixbuf.get_width(),pixbuf.get_height();ratio=min(size/max(1,w),size/max(1,h))
                    w,h=max(1,round(w*ratio)),max(1,round(h*ratio))
                    scaled=pixbuf.scale_simple(w,h,GdkPixbuf.InterpType.BILINEAR)
                    canvas=GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB,True,8,size,size);canvas.fill(0)
                    # Ensure matching alpha format for copy_area.
                    if not scaled.get_has_alpha():scaled=scaled.add_alpha(False,0,0,0)
                    scaled.copy_area(0,0,w,h,canvas,(size-w)//2,(size-h)//2);pixbuf=canvas
                cache[key]=pixbuf
            else:cache[key] = svg_pixbuf(modern_svg(app_id),size,size)
        return Gtk.Image.new_from_pixbuf(cache[key])
    def button(app_id, dock=False):
        label = 'Aplikacje' if app_id == 'apps' else MODERN_BY_ID[app_id][1]
        b = Gtk.Button(); b.get_style_context().add_class('modern-app'); b.set_relief(Gtk.ReliefStyle.NONE)
        b.set_tooltip_text(label); b.get_accessible().set_name(label)
        b.set_size_request(58 if dock else 108, 60 if dock else 92)
        v = modern_box(spacing=3); v.set_halign(Gtk.Align.CENTER); v.set_valign(Gtk.Align.CENTER)
        v.pack_start(picture(app_id, 54 if dock else 66), False, False, 0)
        if not dock:
            text = Gtk.Label(label=label); text.set_max_width_chars(13); text.set_ellipsize(Pango.EllipsizeMode.END); v.pack_start(text, False, False, 0)
        b.add(v); b.modern_id = app_id
        import time
        suppress=[0.0]
        def click(_b):
            if time.monotonic()>=suppress[0]:modern_launch(window,app_id)
        b.connect('clicked',click)
        def app_menu():
            popup=Gtk.Popover.new(b);box=modern_box(spacing=8);box.set_border_width(12)
            box.pack_start(modern_label(label,'section'),False,False,0)
            open_app=Gtk.Button(label='Otwórz');open_app.set_size_request(-1,46)
            open_app.connect('clicked',lambda *_:(popup.popdown(),modern_launch(window,app_id)))
            box.pack_start(open_app,False,False,0)
            if app_id!='apps':
                app=MODERN_BY_ID[app_id];box.pack_start(modern_label('Kategoria: '+app[2],'muted'),False,False,0)
                def menu_item(title,operation):
                    item=Gtk.Button(label=title);item.set_size_request(-1,46)
                    item.connect('clicked',lambda *_:(popup.popdown(),GLib.idle_add(catalog_action,operation,app_id)))
                    box.pack_start(item,False,False,0)
                pinned=app_id in modern_catalog_dock(catalog_state[0])
                menu_item('Odepnij z docka' if pinned else 'Przypnij do docka','unpin' if pinned else 'pin')
                if not dock:
                    menu_item('Przesun wczesniej','earlier');menu_item('Przesun pozniej','later')
                    menu_item('Ukryj z pulpitu','hide')
                def information(*_):
                    popup.popdown()
                    detail=app[1]+'\nKategoria: '+app[2]
                    native=MODERN_NATIVE.get(app_id)
                    if native is not None:detail+='\n'+str(native.get_id())+'\n'+(native.get_description() or '')[:500]
                    modern_error(window,detail)
                item=Gtk.Button(label='Informacje o aplikacji');item.connect('clicked',information);box.pack_start(item,False,False,0)
            close=Gtk.Button(label='Zamknij');close.connect('clicked',lambda *_:popup.popdown());box.pack_start(close,False,False,0)
            popup.add(box);popup.connect('closed',lambda p:p.destroy());popup.show_all();popup.popup()
        hold=Gtk.GestureLongPress.new(b);hold.set_touch_only(True);hold.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        def held(gesture,_x,_y):
            gesture.set_state(Gtk.EventSequenceState.CLAIMED);suppress[0]=time.monotonic()+1.5;app_menu()
        hold.connect('pressed',held)
        def secondary(_b,event):
            if event.button==3:app_menu();return True
            return False
        b.connect('button-press-event',secondary);b.modern_hold=hold
        return b
    for app in MODERN_APPS: grid.add(button(app[0]))
    def matches(child, *_): return modern_match(MODERN_BY_ID[child.get_child().modern_id], search.get_text(), category.get_active_text() or 'Wszystkie')
    grid.set_filter_func(matches)
    search.connect('search-changed', lambda *_:grid.invalidate_filter()); category.connect('changed', lambda *_:grid.invalidate_filter())
    category_badge=modern_label('Wszystkie','muted')
    header.pack_start(category_badge)
    category.connect('changed',lambda *_:category_badge.set_text((category.get_active_text() or 'Wszystkie')))
    swipe=Gtk.GestureDrag.new(grid);swipe.set_touch_only(True);swipe.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
    def category_gesture(gesture):
        ok,x,y=gesture.get_start_point()
        return ok and x < grid.get_allocated_width()-65
    def claim_drag(gesture,dx,dy):
        if category_gesture(gesture) and abs(dx)>=70 and abs(dx)>=abs(dy)*1.6:gesture.set_state(Gtk.EventSequenceState.CLAIMED)
    swipe.connect('drag-update',claim_drag)
    def finish_drag(gesture,dx,dy):
        index=category.get_active();next_index=modern_swipe_category(index,dx,dy,len(MODERN_CATEGORIES))
        if next_index!=index and category_gesture(gesture):
            gesture.set_state(Gtk.EventSequenceState.CLAIMED);category.set_active(next_index)
    swipe.connect('drag-end',finish_drag);window.modern_swipe=swipe
    dock = modern_box(False, 8, 'modern-dock'); dock.set_halign(Gtk.Align.CENTER)
    for app_id in MODERN_DOCK: dock.pack_start(button(app_id, True), False, False, 0)
    dock_scroll = Gtk.ScrolledWindow(); dock_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER); dock_scroll.set_propagate_natural_height(True); dock_scroll.set_propagate_natural_width(False); dock_scroll.set_min_content_width(1); dock_scroll.add(dock); page.pack_end(dock_scroll, False, False, 0)
    leave_full = Gtk.Button(label='Wyjdź z pełnego ekranu'); leave_full.set_no_show_all(True)
    leave_full.set_halign(Gtk.Align.CENTER); page.pack_end(leave_full, False, False, 0)
    leave_full.connect('clicked', lambda *_:full.set_active(False))
    def toggle_full(b):
        if b.get_active():
            window.fullscreen(); pop.popdown()
            if not home: leave_full.show()
        else: window.unfullscreen(); leave_full.hide()
    full.connect('toggled', toggle_full)
    def keypress(_w, event):
        if event.keyval == Gdk.KEY_F11:
            full.set_active(not full.get_active()); return True
        if event.keyval == Gdk.KEY_Escape and full.get_active():
            full.set_active(False); return True
        return False
    window.connect('key-press-event', keypress)
    # Refresh the live readings every ten seconds. Only changed rings redraw.
    previous = [None]
    def set_metric(key, text, fraction, detail=None):
        fraction = max(0.,min(1.,fraction))
        if key in rings:
            img, label, color = rings[key]; state = (theme[0], text, round(fraction,3), color)
            if ring_cache.get(key) != state:
                img.set_from_pixbuf(svg_pixbuf(modern_ring_svg(theme[0], fraction, color, text),86,86)); ring_cache[key] = state
            label.set_text(detail or '—'); return
        value, bar = metrics[key]; value.set_text(text); bar.set_fraction(fraction)
    def refresh():
        now = datetime.datetime.now(); clock.set_text(now.strftime('%H:%M')); date.set_text(modern_date_label(now))
        mem, battery = system_status(); status.set_text('Obraz '+modern_image_version()+' · OTA '+modern_shell_version()+' · Aurora 3.8')
        current_mode=modern_mode_state()
        if current_mode:
            requested=current_mode.get('requested','auto');effective=current_mode.get('effective','unknown')
            mode_status.set_text({'auto':'Auto','laptop':'Laptop','tablet':'Tablet'}.get(requested,requested)+' → '+{'vm':'VM','laptop':'Laptop','tablet':'Tablet','unknown':'Nieznany'}.get(effective,effective))
        network = modern_network_status(Path('/sys/class/net'))
        connection_value.set_text(network)
        battery_value.set_text('Bateria: '+str(battery)+'%' if battery is not None else 'Brak odczytu baterii')
        top_status.set_text(('Bateria  '+str(battery)+'%  •  ' if battery is not None else '')+now.strftime('%H:%M'))
        try:
            previous[0], cpu = modern_cpu(previous[0], Path('/proc/stat').read_text())
            set_metric('cpu', '—' if cpu is None else str(cpu)+'%', 0 if cpu is None else cpu/100, 'Obciążenie')
        except OSError: set_metric('cpu','—',0,'Obciążenie')
        total = mem.get('MemTotal',0); avail = mem.get('MemAvailable',total); used = max(0,total-avail)
        frac = used/total if total else 0
        set_metric('ram',f'{frac:.0%}' if total else '—',frac,f'{used} MB' if total else '—')
        rings['ram'][0].set_tooltip_text(f'RAM: {used} / {total} MiB')
        logical, physical, cap = modern_zram(Path('/sys/block'))
        frac = physical/(total*1048576) if total and cap else 0
        set_metric('zram',f'{frac:.0%}' if cap and total else '—',frac,f'{physical//1048576} MB' if cap else '—')
        rings['zram'][0].set_tooltip_text('Fizyczne zużycie RAM przez ZRAM (nie nominalna pojemność)')
        try:
            disk = shutil.disk_usage('/'); set_metric('disk',f'{disk.used/2**30:.1f} / {disk.total/2**30:.1f} GB',disk.used/disk.total)
        except (OSError, ZeroDivisionError): set_metric('disk','—',0)
        return True
    refresh(); timer = GLib.timeout_add_seconds(10,refresh)
    window.connect('destroy',lambda *_:GLib.source_remove(timer))
    last_layout = [None]
    def adapt(_w=None, allocation=None):
        width=window.get_allocated_width(); height=window.get_allocated_height()
        if allocation is not None: width,height=allocation.width,allocation.height
        # Query the monitor even if GTK's natural size is wider than it.
        if home:
            display=Gdk.Display.get_default()
            if display:
                monitor=(display.get_monitor_at_window(window.get_window()) if window.get_window() else None)
                monitor=monitor or display.get_primary_monitor() or (display.get_monitor(0) if display.get_n_monitors() else None)
                if monitor:
                    rect=monitor.get_geometry(); width,height=rect.width,rect.height
        policy=modern_screen_policy(width,height)
        if policy is None: return
        key=tuple(policy.values())
        if key==last_layout[0]: return
        last_layout[0]=key
        window.modern_layout_policy=policy
        compact=policy['compact']; columns=policy['columns']
        page.set_margin_bottom(policy['bottom']); page.set_margin_start(12 if compact else 22); page.set_margin_end(12 if compact else 22)
        middle.set_orientation(Gtk.Orientation.VERTICAL if compact else Gtk.Orientation.HORIZONTAL)
        side.set_orientation(Gtk.Orientation.VERTICAL if not compact or policy['stack'] else Gtk.Orientation.HORIZONTAL)
        side.set_size_request(-1 if compact else 320,-1)
        # Lower min before setting max, then raise min. Avoid GTK's min/max clamp.
        grid.set_min_children_per_line(2); grid.set_max_children_per_line(columns); grid.set_min_children_per_line(columns)
        storage.set_visible(not compact); connection.set_visible(not compact)
        category_badge.set_visible(not compact)
        dock_scroll.set_min_content_width(1); dock_scroll.set_propagate_natural_width(False)
        dock.set_spacing(4 if compact else 8)
    pending_layout=[False]
    def schedule_layout(*_):
        if pending_layout[0]: return
        pending_layout[0]=True
        def run():
            pending_layout[0]=False; adapt(); return False
        GLib.idle_add(run)
    overlay=Gtk.Overlay();overlay.add(page)
    feedback=modern_add_feedback(overlay)
    def edge_navigation(action,check_keyboard=True):
        feedback(action)
        if check_keyboard and modern_osk_visible() is True:
            modern_hide_osk()
            if action=='back':return
        if action=='menu':
            pop.popdown()
            search_button.set_active(False);search.set_text('');category.set_active(0)
            modern_focus_home(window)
        elif pop.get_visible():pop.popdown()
        elif search_button.get_active():search_button.set_active(False)
        elif category.get_active()!=0:category.set_active(0)
    window.modern_edge=modern_install_edge_drag(window,edge_navigation)
    window.add(overlay);window.connect('size-allocate',schedule_layout)
    global_stop=[None];toggle_guard=[False]
    def stop_global(*_):
        if global_stop[0]:global_stop[0]();global_stop[0]=None
    def set_global(b):
        if toggle_guard[0] or '--smoke-test' in sys.argv:return
        pref=modern_system_gesture_pref()
        try:
            if b.get_active():
                if not home or not modern_system_gesture_available():raise RuntimeError('Najpierw zainstaluj pakiety w Aktualizacje > Gesty systemowe (beta), potem wlacz te opcje w menu Aurora.')
                stop_global();global_stop[0]=modern_start_system_gestures(window,edge_navigation)
                pref.parent.mkdir(parents=True,exist_ok=True);pref.write_text('on\n')
            else:stop_global();pref.unlink(missing_ok=True)
        except Exception as err:
            stop_global();toggle_guard[0]=True;b.set_active(False);toggle_guard[0]=False
            try:pref.unlink(missing_ok=True)
            except OSError:pass
            modern_error(window,str(err)[:200])
    system_gestures.connect('toggled',set_global);window.connect('destroy',stop_global)
    if home and '--smoke-test' not in sys.argv and modern_system_gesture_enabled():
        GLib.idle_add(lambda: (system_gestures.set_active(True),False)[1])
    # The monitor is event driven: no polling, package scans or daemon.
    catalog_pending=[0];catalog_dead=[False];catalog_monitor=[None,None]
    catalog_fingerprint=[None]
    def refresh_catalog(apps=None,force=False):
        if catalog_dead[0]:return False
        try:
            rows,native,terms,icons=modern_catalog_snapshot(Gio.AppInfo.get_all() if apps is None else apps, 'modern_aurora_page' in globals())
        except (GLib.Error,OSError,RuntimeError,TypeError,ValueError) as err:
            print('Aurora catalog scan failed:',err,file=sys.stderr);return False
        fingerprint=(rows,terms,icons)
        if not force and fingerprint==catalog_fingerprint[0]:return False
        old=dict(catalog_state[0]);catalog_fingerprint[0]=fingerprint
        catalog_state[0]=modern_catalog_reconcile(catalog_state[0],rows)
        for key in list(MODERN_NATIVE):MODERN_BY_ID.pop(key,None)
        MODERN_NATIVE.clear();MODERN_NATIVE.update(native)
        MODERN_BY_ID.update(rows);MODERN_SEARCH_TERMS.clear();MODERN_SEARCH_TERMS.update(terms)
        MODERN_RECENT.clear();MODERN_RECENT.update(catalog_state[0]['recent'])
        # Rebuild only on catalog or preference change; release old widgets
        # and pixbufs instead of accumulating cached native icons.
        for child in list(grid.get_children()):child.destroy()
        for child in list(dock.get_children()):child.destroy()
        for key in list(cache):
            if key[0].startswith('desktop:'):cache.pop(key,None)
        for key in catalog_state[0]['order']:
            if key not in catalog_state[0]['hidden']:grid.add(button(key))
        pinned=modern_catalog_dock(catalog_state[0]);window.modern_catalog_custom_dock=tuple(pinned)!=MODERN_DOCK
        for key in pinned:dock.pack_start(button(key,True),False,False,0)
        grid.show_all();dock.show_all();grid.invalidate_filter()
        # Rotation can retain the same policy; new widgets still need sizing.
        last_layout[0]=None;adapt();schedule_layout()
        if not catalog_smoke and old!=catalog_state[0]:
            try:modern_catalog_save(modern_catalog_file(),catalog_state[0])
            except OSError as err:print('Aurora catalog preferences:',err,file=sys.stderr)
        return False
    def catalog_action(action,key=None):
        if catalog_dead[0]:return False
        if not modern_catalog_change(catalog_state[0],action,key):
            if action=='pin':modern_error(window,'Dock miesci maksymalnie 16 ikon. Odepnij jedna z aplikacji.')
            return False
        try:
            if not catalog_smoke:modern_catalog_save(modern_catalog_file(),catalog_state[0])
        except OSError as err:modern_error(window,'Nie zapisano ustawien: '+str(err))
        refresh_catalog([] if catalog_smoke else None,force=True)
        return False
    def catalog_changed(*_):
        if catalog_dead[0]:return
        if catalog_pending[0]:GLib.source_remove(catalog_pending[0])
        def apply_catalog():
            catalog_pending[0]=0;return refresh_catalog()
        catalog_pending[0]=GLib.timeout_add(450,apply_catalog)
    def stop_catalog(*_):
        catalog_dead[0]=True
        if catalog_pending[0]:GLib.source_remove(catalog_pending[0]);catalog_pending[0]=0
        mon,handler=catalog_monitor
        if mon is not None and handler is not None:mon.disconnect(handler)
    restore_apps=Gtk.Button(label='Przywroc ukryte aplikacje')
    restore_apps.connect('clicked',lambda *_:(pop.popdown(),GLib.idle_add(catalog_action,'restore')))
    options.pack_start(restore_apps,False,False,0);restore_apps.show()
    reset_apps=Gtk.Button(label='Resetuj uklad aplikacji i docka')
    reset_apps.connect('clicked',lambda *_:(pop.popdown(),GLib.idle_add(catalog_action,'reset')))
    options.pack_start(reset_apps,False,False,0);reset_apps.show()
    rescan_apps=Gtk.Button(label='Odswiez aplikacje')
    rescan_apps.connect('clicked',lambda *_:(pop.popdown(),GLib.idle_add(refresh_catalog,None,True)))
    options.pack_start(rescan_apps,False,False,0);rescan_apps.show()
    window.connect('destroy',stop_catalog)
    # Deterministic native GTK smoke fixture, no real app launches or writes.
    def catalog_smoke_test():
        class FixtureApp:
            def get_id(self):return 'org.tabletos.CatalogSmoke.desktop'
            def should_show(self):return True
            def get_display_name(self):return 'Aurora Catalog Fixture'
            def get_categories(self):return 'Network;Utility;'
            def get_description(self):return 'Catalog smoke test'
            def get_icon(self):return Gio.ThemedIcon.new('application-x-executable')
        app=FixtureApp();key='desktop:'+app.get_id()
        refresh_catalog([app],True)
        assert key in MODERN_BY_ID and len(grid.get_children())==len(MODERN_APPS)+1
        assert modern_match(MODERN_BY_ID[key],'catalog fixture','Internet')
        assert key in MODERN_RECENT
        assert cache[(key,66)].get_width()==66
        search_button.set_active(True);category.set_active(5);search.set_text('catalog fixture');grid.invalidate_filter()
        assert sum(c.get_child_visible() for c in grid.get_children())==1
        search.set_text('');category.set_active(0);search_button.set_active(False);grid.invalidate_filter()
        assert modern_catalog_change(catalog_state[0],'pin',key)
        refresh_catalog([app],True)
        assert dock.get_children()[1].modern_id==key and dock.get_children()[1].get_visible()
        assert modern_catalog_change(catalog_state[0],'hide',key)
        refresh_catalog([app],True)
        assert not any(c.get_child().modern_id==key for c in grid.get_children())
        assert modern_catalog_change(catalog_state[0],'restore')
        refresh_catalog([app],True)
        assert any(c.get_child().modern_id==key for c in grid.get_children())
        refresh_catalog([],True)
        assert key not in MODERN_BY_ID and not any(k[0]==key for k in cache)
        print('PASS: native GTK catalog discovery, search, pin, hide, restore, uninstall')
    window.modern_catalog_smoke=catalog_smoke_test

    window.modern_widgets = (grid, dock, chooser, cache, search, category, css_errors, rings)
    window.modern_layout = lambda: modern_layout_metrics(window,grid,scroll,dock_scroll)
    window.show_all()
    # Build hidden search controls but keep them out of the default composition.
    tools.set_no_show_all(False); tools.show_all(); tools.set_no_show_all(True); tools.hide()
    adapt(); schedule_layout()
    if not catalog_smoke:
        refresh_catalog()
        try:
            mon=Gio.AppInfoMonitor.get();catalog_monitor[:]=[mon,mon.connect('changed',catalog_changed)]
        except (GLib.Error,AttributeError,RuntimeError) as err:print('Aurora catalog monitor:',err,file=sys.stderr)
    if home:
        full.set_active(True)
        # Phoc can first announce a portrait mode, then reconfigure to 1280x800.
        # Re-request fullscreen on monitor changes while the user wants it.
        screen=window.get_screen()
        def mode_changed(*_):
            if full.get_active(): window.fullscreen()
            schedule_layout()
        handlers=[screen.connect('size-changed',mode_changed),screen.connect('monitors-changed',mode_changed)]
        window.connect('destroy',lambda *_:[screen.disconnect(h) for h in handlers])
        seen=[None]
        def mapped():
            if not window.get_mapped(): return True
            metrics=modern_layout_metrics(window,grid,scroll,dock_scroll)
            if modern_layout_ready(metrics):
                if seen[0]!=(theme[0],metrics):
                    modern_ready_marker(window,theme[0],metrics); seen[0]=(theme[0],metrics)
            elif seen[0] is not None:
                runtime=os.environ.get('XDG_RUNTIME_DIR')
                if runtime:
                    p=Path(runtime)/'tabletos-modern-ready'
                    try:
                        if p.read_text().split()[1]==str(os.getpid()):p.unlink()
                    except (OSError,IndexError): pass
                seen[0]=None
            return True
        timer_layout=GLib.timeout_add_seconds(2,mapped)
        window.connect('destroy',lambda *_:GLib.source_remove(timer_layout))
    return window


def create_window():
    if '--classic' in sys.argv: return create_classic_window()
    return create_modern_window()


_MODERN_SMOKE_STATUS = 1

def modern_smoke(window):
    """Xvfb checks actual GTK/SVG/CSS construction; the real Wayland test is separate."""
    global _MODERN_SMOKE_STATUS
    try:
        grid, dock, chooser, cache, search, category, css_errors, rings = window.modern_widgets
        assert window.get_mapped() and window.get_allocated_width() > 500
        assert len(grid.get_children()) == 27 and len(dock.get_children()) == 10
        # Verify the real mapped GTK tree, not only the pure geometry helper.
        def descendants(widget):
            yield widget
            if isinstance(widget,Gtk.Container):
                for child in widget.get_children(): yield from descendants(child)
        for widget in descendants(window):
            if isinstance(widget,Gtk.Button):
                assert widget.get_label() not in ('↑  Aplikacje','‹','Gemini')
            if isinstance(widget,Gtk.Entry):
                assert widget.get_placeholder_text() != 'Zapytaj Gemini...'
        assert isinstance(window.modern_edge,Gtk.GestureDrag)
        assert MODERN_BY_ID['youtube'][1:4]==('AuroraTube','Multimedia','tube')
        assert MODERN_BY_ID['teams'][2:4]==('Microsoft','web')
        assert MODERN_BY_ID['onedrive'][2:4]==('Microsoft','onedrive')
        assert len(cache) == 37 and all(p.get_width() > 0 and p.get_height() > 0 for p in cache.values())
        assert set(rings) == {'cpu','ram','zram'} and all(x[0].get_pixbuf() is not None for x in rings.values())
        metrics=window.modern_layout()
        if '--portrait-test' not in sys.argv:
            assert metrics[0]>=1150 and metrics[4]==6 and metrics[5], metrics
        else:
            assert metrics[0]<=metrics[2]+2 and metrics[4]==4, metrics
            assert window.modern_layout_policy['portrait'] and window.modern_layout_policy['bottom']>=40
        snapshot = modern_arg('--snapshot')
        if snapshot:
            # This path is used only with --smoke-test in Xvfb CI.
            target = Path(snapshot); target.parent.mkdir(parents=True,exist_ok=True)
            gdkwin = window.get_window()
            frame = Gdk.pixbuf_get_from_window(gdkwin, 0, 0, gdkwin.get_width(), gdkwin.get_height())
            assert frame is not None and frame.get_width() > 500 and frame.get_height() > 400
            frame.savev(str(target), 'png', [], [])
        for theme in MODERN_THEMES: chooser.set_active_id(theme)
        chooser.set_active_id(modern_read_theme())
        assert not css_errors, css_errors
        search.set_text('Netflix'); grid.invalidate_filter()
        assert sum(c.get_child_visible() for c in grid.get_children()) == 1
        search.set_text(''); grid.invalidate_filter()
        assert sum(c.get_child_visible() for c in grid.get_children()) == 27
        print('PASS: Modern GTK window, 27 apps, 10 dock icons, three live rings, all themes and search')
        window.modern_catalog_smoke()
        _MODERN_SMOKE_STATUS = 0
    except Exception as err:
        print('FAIL: Modern GTK smoke test:', repr(err), file=sys.stderr)
    finally: Gtk.main_quit()
    return False

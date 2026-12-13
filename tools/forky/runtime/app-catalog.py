#!/usr/bin/python3
# Original TabletOS pictograms, not official vendor artwork.
CATALOG_ROWS = [('google-docs', 'Dokumenty Google', 'https://docs.google.com/document/', 'Office;'), ('google-sheets', 'Arkusze Google', 'https://docs.google.com/spreadsheets/', 'Office;'), ('google-slides', 'Prezentacje Google', 'https://docs.google.com/presentation/', 'Office;'), ('google-drive', 'Dysk Google', 'https://drive.google.com/', 'Office;Network;'), ('google-gmail', 'Gmail', 'https://mail.google.com/', 'Network;Email;'), ('google-calendar', 'Kalendarz Google', 'https://calendar.google.com/', 'Office;Calendar;'), ('google-keep', 'Google Keep', 'https://keep.google.com/', 'Office;'), ('google-maps', 'Mapy Google', 'https://maps.google.com/', 'Network;'), ('google-photos', 'Zdjecia Google', 'https://photos.google.com/', 'Graphics;'), ('google-meet', 'Google Meet', 'https://meet.google.com/', 'Network;'), ('google-gemini', 'Gemini', 'https://gemini.google.com/', 'Network;'), ('netflix', 'Netflix', 'https://www.netflix.com/', 'AudioVideo;'), ('spotify', 'Spotify', 'https://open.spotify.com/', 'AudioVideo;Audio;'), ('youtube', 'AuroraTube', None, 'AudioVideo;Video;'), ('max', 'HBO Max', 'https://www.hbomax.com/', 'AudioVideo;Video;'), ('prime', 'Prime Video', 'https://www.primevideo.com/', 'AudioVideo;Video;'), ('teams', 'Microsoft Teams', 'https://teams.microsoft.com/', 'Network;'), ('onedrive', 'OneDrive', 'https://onedrive.live.com/', 'Office;Network;'), ('kids', 'Mali Odkrywcy', None, 'Education;'), ('update', 'Aktualizacje TabletOS', None, 'System;Settings;'), ('support', 'Zbierz logi', None, 'System;')]
CATALOG_ICONS = {
    'google-docs': 'iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAYAAADDPmHLAAACI0lEQVR42u3a21FCQRBFUW4XoeCPJIYRSWL6o7loABbvK9WPtRNgZs6e7oFmswEAAMA4lmd+2O7w8ePIL/N93C9tBBB6bhkWoc+WYRH8bBFC+PVY86wXwc+uBiH82dUghD9bghD+bAlC+LMlCOHPliCEP1uCcFyzCbd/dhUI4c+WQAvQAtz+yVVABRjOtspCv95fyx3uy9tn+jUu2ct/xeAzinBqahhu/ex9hEObvZ/IWP67hZ9hX6cy9S3A7wBuyeT9qQAqAAgAAoAAIAAIAAKAACAACAACgAAgAAiAlmwrLz7Tv26r/o8hhN9zPVoACIDGAmTruVXfAKUfgd3/QKoCgAAgAAgAAoAAIAAIAAJgNYyDV8I4eHD4GdejBYAAaCyAcbBHoHGwFgACgAAgAAgAAoAAIAAIgGsxDl4J4+DB4WdcjxYAAqCxAMbBHoHGwVoACAACgAAgAAgAAoAAIACuxTh4JYyDB4efcT1aAAiAxgIYB3sEGgdrASAACIBGAlT9Pl11fyqACvCX7+N+cUt67etUpuGwZu8nHNrsfZwt9bvDx0+WhVb80SdL8Oda+tZhegSCALeXDtTgUoYqgArwmEGoe/uvrgAk6Bm+FoDrBVAF+t3+mysACXqFf1cLIEGf8O9+A5CgR/gPPQJJUD/8h78FkKB2+JvNhWngLWSaHAr+SRVANagd/qoVQDWoFfy/CkCG3KE/VQAyaKcAAABIxi84xtHKitsspwAAAABJRU5ErkJggg==',
    'google-sheets': 'iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAYAAADDPmHLAAACIElEQVR42u3d0XHCMBBFUVvjGkhd0E74JO2EukIT5J+ZjB0jy9buuQ0Y6129NUYzDAMAAADSMba82Ol2flryeR7X+xhGAKEfW4ZR6LllGAWfW4Qi/P6oudaj4HO3QRF+7jYows8tQRF+bgmK8HNLUISfW4Ii/NwSFMuVm2L3526BIvzcEhgBRoDdn7kFNIAGAAHUf9oxoAE0AAig/tOOAQ2QnGmvC/98flv9Fz6+LvEFEPz82rQUoQj/uCKEEkD4x1yvIvzcEvgW4D2A3Z+5BTSABgABkJap1w/++rJkq1nZ6joaAAQAAUAAEAAEAAFAABAABAABQAAQAARAXQ7xc3CNc/CtztLXvs7ePy9rACMABIBngD1ZMwcdCdMAIAAIAAKAACAACAACgAAgAAgAAoAAmMGJoJ2v40QQCAACIPMzgBNBGgAEAAFAABAABAABQAAQAAQAAUAAEAAb0O1fxrT6VS76395pACMABAABtqLVad2obL1+GkAD9G+x3d9BA5DgmOtVIt6U8Jcz7XVz0V+w9LJBpkw3i4Uj4HG9j5YmFn9l6mugBgABjIGU9a8BQAACrKwO9F//GgDzAmiBuLt/cQOQIGb4RgCWC6AF4u3+fzcACWKFv2oEkCBO+KufAUgQI/y3HgJJ0H/4b38LIEHf4Q/DMFQL8HQ7P8XRT/DV3wNog/7Cr9oA2qCv4DcVgAzHDr2pAGQwTgEAAHAwfgH6Ic3mjgjD/wAAAABJRU5ErkJggg==',
    'google-slides': 'iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAYAAADDPmHLAAACMklEQVR42u3c4VXCQBREYfJOKsAepDWpCFvDHqQF/O8BiYBxd+e7BRjYuTtvCcHNBgAAAHFMa17seNieLfltdvvTNIwAQm9bhkno2TJMgs8WoYTfH89c60nw2W1Qws9ugxJ+tgQl/GwJSvjZEpTwsyUo4WdLUJYrm7L7s1ughJ8tgRFgBNj9yS2gATQACKD+Y8eABghnXvuCr2+fVv0GH+8vq11rWqv+Bf//Ilx6eKTs+nZZY91K+NkSOAT6GGj3J7eABtAAIAAIAAKAACAACAACgAAgAAgAAgzFmk/bEKDR8ElgBCBNgO+7XgsECXAtbBIECCBkDUCQVAGWhpssQdnZ2RKU8J0BECxOCTFbghK+ESD8YJGcAcIlKGEZAcIPFquEny2BM0C4BCUUZwDhBwtXws+WwBnACLD7k1tg7unF+qdTRgAIAAKAACAACAACgAAgAFoUwFe27a+jBtAA/dpr93fSACRod93mtd+Mb/Ta2jDzyG/uGj9J6LeBIAAIAAKAACAACAACgAAgAAgAAoAAIAAIAAKgd+aeX/xfPF1079/s9UGSiw2w258me2MsrmVqBDgDgADGQGT9awAQIJ2bNX88bM+Wacz61wC4LYDD4Li7f3EDkGDM8I0ALBdAC4y3+3/dACQYK/y7RgAJxgn/7jMACcYI/6FDIAn6D//hTwEk6Dv8zWbBreCluGXcV/BPvw+gDfoL/6kNoA36Cv5PBSBD26GvKgAZjFMAAAA0xhcP0N+WBsr+pAAAAABJRU5ErkJggg==',
    'google-drive': 'iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAYAAADDPmHLAAACgElEQVR42u3c0VECMRSFYfbOFqMlaFlah5alJWg3+uT4IgMi7ubmfP+jw0CS8+ckAno4AAAAII5lyxe7eXj5sOSneX++X6YRQOhjy7AIPVuGRfDZIpTw+3HNtV4En90GJfzsNijhZ0tQws+WoISfLUEJP1uCEn62BGW5sim7P7sFSvjZEjgCHAF2f3ILaAANAAKo/9hjQANoABBA/cceAxpAA4AAIAAIAAIgjdUSfPP2dHfyMbePrwRIC/3Y42eQYRX6dZ6nqwwl/LGfVwM0CujrNTq1QQk/uw1K+NkSlPCzJSjhZ0tQws+WoISfPS6fBYRTdn/2+DSABrD7k8epATSA3Z88Xg2gAZBM64+Du34GTwCBH96e7ob43sAqeHeAoYOfOfwR5rZamHHmuseRUMLPnnuNNHln/fYSlF2fLUEJP1uCEn62BN4KDpeg7P5sCUr42TgCwlug7H4NAALY/anHgAbQACCA+icAMu8BBNAAIAAIAAKAACAACPAfzPZv1gkAAmB7rt2k1Xnw0ADoJoAW0AAYaPPULBNBswYggSMAA2yYmnFSaNQAJNh3jWr2CQq/yR3g9vGVCDtsjEqctPAH/y0gvQ22nHuNvhBpImw93+qyKAki7DHHtfMC/eavZPYW6NhY9x7X8tMPbx5ePlzD5uP9+X456wj46YGYL/w2dwCEXwKxgwCOgfnrXwOAAAS4sDrQv/41AE4LoAXm3f1nNwAJ5gzfEYDzBdAC8+3+XzcACeYK/6IjgATzhH/xHYAEc4T/p0sgCfqH/+ffAkjQO/zD4cg3gi7Bt4h6BX/19wG0Qb/wr9oA2qBX8P8qABnGDn1TAcjgOAUAAMBgfAKq9xofntpxCQAAAABJRU5ErkJggg==',
    'google-gmail': 'iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAYAAADDPmHLAAAC5ElEQVR42u2dO3KDQBAFlykuhSLp5FIEx5IjJyrLLL/dmXndmcuBzL7eN4ANLgUAAAAA5Bhafth8n94s+Tq31zKkEYDQfcswELq2DAPBa4tghB+PM9d6IHjtNjDC124DI3xtCYzwtSUwwteWwAhfWwIjfG0JjOXSxtj92i1ghK8tASOAEcDuV24BGoAGAASg/mXHAA1AAwACUP+yY4AGoAEAAQABAAEAAQABQIqxx4dOz5mV/8LyuOUVgODr16iVCCPBa4tghB9DBE4CIZ4Aa/a2PuGJeuJ3ZQtY74NWl6D3OliP3f95sMvjJifCX8f83xpc1QLWy3jlkeBpDczLgatI4G0NmgpQW2NZJag9rpaXzs1vBdfe4Pj9fob7CB6D734VoNIGnsPvKoCCBN7D7y7AVgmiiLDlZ+094lzcCp6ec5o22BK8h/MbV78LiC5BlF3vVoCoIyFS5bsXINpIiFb5IQSIMhKi7vowAniWIEP4pXT6o9C9Eni4e5gl+DAN4KkNsoUfToCeEmQMP6QArS8VI1/ipRWg1aVi9Eu81AJcPRIy7/pUApw9ErJXfkoBzhoJCpWfVoCjI0Fp16cWYI8EquGXEuRO4BEJau8eqgWfugHODC/7w60SD4fuDVHhyWaZp4O3hqnyWPtYhKg5L1B7n4Hk+wE+Q/79WvFlFmMR5ZsEavCGEHEQAAEAAQABAAEAAQABAAEAAQABAAEAAQABAAEAATbC/wKIsZ40AA0Qz1p2Pw0AUQSgBXyv39jyIPgXcv42ztjjoBDBT2OOCgcJnAQCAgACAAIAAsCaALfXMrA0ufiWKQ1AAwACMAYk658GAARAgJ3VAfHrnwaAdQFogby7v7oBkCBn+IwAqBeAFsi3+zc3ABLkCn/XCECCPOHvPgdAghzhHzoJRIL44R++CkCC2OGXUsppAc736U0ccYI//T4AbRAv/FMbgDaIFfylAiCD79CbCoAMjFMAAAAAcMYPdE+AW3vSt/0AAAAASUVORK5CYII=',
    'google-calendar': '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',
    'google-keep': 'iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAYAAADDPmHLAAACI0lEQVR42u3ai1FCQQxGYW6GCrAa6UuKwL60Gm1BC3B4X5k8vtMAu/ufTRbCZgMAAIBxLM/8sI/j7seRX2Z/+F7aCCD03DIsQp8twyL42SKE8Oux5lkvgp9dDUL4s6tBCH+2BCH82RKE8GdLEMKfLUEIf7YE4bhmE27/7CoQwp8tgRagBbj9k6uACjCcbZWFvr59lTvcz/eX9Gtcspf/isFnFOHU1DDc+tn7CIc2ez+Rsfx3Cz/Dvk5l6luA3wHcksn7UwFUABAABAABQAAQAAQAAUAAEAAEAAFAABAALdlWXnymf91W/R9DCL/nerQAEACNBcjWc6u+AUo/Arv/gVQFAAFAABAABAABQAAQAATAahgHr4Rx8ODwM65HCwAB0FgA42CPQONgLQAEAAFAABAABAABQAAQANdiHLwSxsGDw8+4Hi0ABEBjAYyDPQKNg7UAEAAEAAFAABAABAABQABci3HwShgHDw4/43q0ABAAjQUwDvYINA7WAkAAEACNBKj6fbrq/lQAFeAv+8P34pb02tepTMNhzd5POLTZ+zhb6j+Ou58sC634o0+W4M+19K3D9AgEAW4vHajBpQxVABXgMYNQ9/ZfXQFI0DN8LQDXC6AK9Lv9N1cAEvQK/64WQII+4d/9BiBBj/AfegSSoH74D38LIEHt8DebC9PAW8g0ORT8kyqAalA7/FUrgGpQK/h/FYAMuUN/qgBk0E4BAACQjF/OMNHHkwbjGgAAAABJRU5ErkJggg==',
    'google-maps': 'iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAYAAADDPmHLAAADCUlEQVR42u2dS1LDQAxEbZUvAbeELSxhC7eEY8AqVVTKIY5je0Z6r9f5zKhbrfl5PAxCCCGEEAKH8cg/e3h5+jHk1/H9/jmWEYCk9y2GUdLZYhglni2EkPx82DLWo8Sz3SAkn+0GIflsEYTks0UQks8WQUg+WwQh+WwRhOFiI8x+tguE5LNFYAmwBJj9ZBeYSMH4evtY/NnH12dETCYJX/bdqoIYq9n/PaRXdodLu4aT2b7+vyq4wiTxbCFEZvtvSX6P7VgzG5jMerYbhOTz3CCtALIEN5MIQvLZ7Q2DyW53GER2+8PgsfsRBo3dH88DwBFmC7tfYZDY/bMEWALMDnI/dQA4JmJW/Ldjd1Q7vt4+utg5RB0KXRLw02co5WiSeLYQuhgD7Bnke212T5vuQVxh5rcVgQLonPzqInAaCEdzAexRB/fK1j1+t/U4QAfQAaz95LGADqADCAUgFIBQAEIBCAWQHHsvrFTbHdQBdIC2yLS8mmnZWgcQbAFsna1VTwaVdoCtSKt8LKwLAfR87Krn42pbAHEodM0FTp4KhgqBQvwJs9eHtronkBT8FvY/d12s00CngeysoPdTB9ABzA5y/8IgsftlCbAEmC3k/oRBY/cjDB67/WEQ2e0Og8lubxhUtljTTQN7D67vDAIHOeNYxYUgONIKoLdsyzpTSe0AvQS93JtDhSVAFwBkfxkHaEVChb2KMiXgaDKqbFQ5BnAMUAdHZWWlswreEwgm3xIgagog013BCiCJCLwuXigAqgv4xhCwCKo/qWQJsATUx9osJjytjHGAW8mkPKo+K4C5myREblziFDUGWJrVlOxHDgKvkUsi/18BWAbq2z92Gngpy2nZj14HOCebSP5VAVgGats/2gH+Zj01+4fhwk2h52h1c6jYN/sXO4CloCb5+BIgbhCALlAv+292AEVQi/xVJUAR1CF/9RhAEdQg/65BoCLIT/7dswBFkJv8YVi4ELQELhblIn7zdQDdIB/5mzqAbpCL+F0FoBj6Jv1QASgGy6kQQgghhOgMv/evUPwWvEkQAAAAAElFTkSuQmCC',
    'google-photos': 'iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAYAAADDPmHLAAACt0lEQVR42u3d3VnjMBSE4fg8LmtpAKqAwqAKaAD6Yq/2hmeDk/gnkuad24Q40nxnjiQbOJ2IiIiIKE7TkRd7ffz8NuXLevl4mIYBgOltwzAxPRuGifHZIBTz+9OWcz0xPjsNivnZaVDMz4agmJ8NQTE/G4JifjYExfxsCMp0ZatUf3YKFPOzIdACtADVn5wCEkACEADEf2wbkAASgAAg/mPbwHyPL/P8/ocjZ/T29HXo9WbGt6V/c3QUCDPjs0Eo5vcBgl0A9QeA6m9/HiWABFD9ySkgASQAAYAAQJmaTcE6nTup62URLAF2MH/pNQkwsPH/e1/LaSABLAJpj+rvpR0A4CAjW4UAAFoAAYAAQAAgANBvWnOg0+phEAAOMNJJIDUr9wJWpMDS4U4PdwQlwE7toJfbwRLgjgtDCUAAIABsol6ewAHAjuaDQAsAQRoADJcAoEgFYITHsgGwY5WDwDnA5hCMBlUxNXu7WQnmb2HYz88YBYKYo+A9DBsBgkoy8dafH3kxGXcz6Fozl97fOxyVUv17XrNnCCrRfOuB4BawZ7T3CEGlVf8lnz3ibwFLgAP39z1BUKnV77s3DsCRE5j8RJGHQsN3BpVe/eljkQDhEJTJyh5XmaTs8WkB4RCUickea5mQbGkB4dCXicgeuwQIh6BUfzYEd/0TMf63oDUAAYCGBEB/72M+JYAEsMpP3iVIAAlgr598RjAfOQj7/vYKZ77HoIDQTmJO5154ffz8Zsc4evl4mCwCCQB0IQDnIoPGiX8JQAAAwI3RQf3HvwSgZQCkwLjVf3ECgGBM87UAuhwAKTBe9V+dACAYy/ybWgAIxjH/5jUACMYwf9UiEAT9m796FwCCvs0/nX55IORaeYCkL+M3PweQBv2Zv2kCSIO+jN8VADC0bfqhAIBBOyUiIiKixvQX6Ko+iDNP5KQAAAAASUVORK5CYII=',
    'google-meet': 'iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAYAAADDPmHLAAACOklEQVR42u3d21XDMBREUVvLNYS6oJ3kM7QT6iJNhApYednWY/YpANCdo5HERzJNAAAAiGPe85cdzp83I7/P9fQzDyOA0NuWYRZ6tgyz4LNFKMLvjzVnPQs+uw2K8LPboAg/W4Ii/GwJivCzJSjCz5agCD9bgmJc2RS7P7sFivCzJXAEOALs/uQW0AAaAARQ/7HHgAbQACCA+o89BjSABgABQAAQAAQAAUAAEAAEQEv8Hi+b/NzFaDODryrA1ovago/vryHntAj+ub99DxH2nNMi+HZEqDGnIvz66/o9XqrNyStg8EteVQFG3f1rrK/mrvcMDN7xuzXA6Lv/2XW2suPdAex6R4DgCeDpSwD3HncAl14CpL94CBAOAQgAAoAAIAAIAAKAACAACAACgAAgAAgAAoAAIAAIAAKAACAACAACgADp1PgEMQKQgAAtStCbCAQIF4EA4SIQIPx+UBIXXWOdrbaBBgg/FkoLuyOx2lsRQQOE3w/K6AvsYV0122DZc1gjfHrolkHVmNNSY3i+MaSdOS2jD7P3ttlaApfA8GcjAcKPIAKEQwACgAAgAAgAAoAAIMD19DMbzVj8l6kG0AAggGMgsv41AAhAgBerA/3XvwbAfQG0wLi7/+EGIMGY4TsC8LgAWmC83f90A5BgrPBfOgJIME74L98BSDBG+G9dAknQf/hvvwJI0Hf40zRNqwV4OH/exNFP8Kv/H0Ab9Bf+qg2gDfoKflMByNB26LsKQAbHKQAAABrjD6+b8MQ8YRw8AAAAAElFTkSuQmCC',
    'google-gemini': 'iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAYAAADDPmHLAAACh0lEQVR42u3b4U3DQBBEYft0NUEh0AAURhqAQqCp8CsSQgp2EgfbO9804Mjz9u05cYZBREREROIy/ufFnl4+j275dD4Oj2MZAJS+bRhGpWfDMCo+G4Sm/P1lyXs9Kj7bBk352TZoys+GoCk/G4Km/GwImvKzIWjKz4aguV3ZaaY/2wJN+dkQWAFWgOlPtkC8Ad7fHhhAABCp/9P0V7fAX10yAAPY/clngeb0n/00YAVYAfSfvAYYgAEEAPQfuwYYgAFMf7IFGIABBAD0H7sGGIABBAD0H7sGGIABTH+yBRiAAQQA9B+7BhiAAQQA9B+7BhiAAUx/sgUYIDzd5F93jefXLwCklD513T3D0BWfbYWu9GwrdMVnW6ErPhuErvTs9dAVn22FrvhsELrSs9dDV3y2FbrSs63QFZ9thbsBcPqwQFjuXu5yBfz88GDYRumrHQJZYTvFr/oYyArrlr46AKywfvGbASARBL8FBK4HvwaGWsH7AKEgeCMocD14JzDUCt4KDrSC/wWEWqFK8af4a1h4SgJwrymtNv0MIHUBWHpaK04/AwgAAFA4S2m7qv4ZQAAAgOK5Vd+V9c8AkgHAtVNcffoZQAAAgJBcqvME/TOAAAAAQZmr9RT9M4DkATA13UnTzwACAAAE5pzm0/R/FoCPw+NoNmrlXKdWgBWQmd+6T9T/nwBYA/X1H78CTlOfOv3OADJMav7p5fPoNtXUPwPINAAOg3Wnf7YBQFCzfCtA5gPAAvWm/2IDgKBW+VetABDUKf/qMwAIapR/0yEQBPsv/+anABDsu/xhmPFV8Nz4ynhfxS/+PQAb7K/8RQ3ABvsq/q4AgGHbpf8rAGCwTkVERERkY/kGhcw+nnK6ISQAAAAASUVORK5CYII=',
    'netflix': 'iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAYAAADDPmHLAAAEGklEQVR42u2d30+VdRzH388XDoLQBJHCjoOAY6212a+tNd1YK1htLW1uLVgX4a+JXGTT+hu6UWu1THOtueoi1mqrjYvMC+dy0UWtVqziR4IylSITQoQ4nv4BPc/xSI7n83m9rj/swPN+Pe/vc/iwgwQAAAAA7ohu5YsdW7s+xyWPp33wVGRGAEJf2jJEhO5bhojgfYsQCD95LOa1jgjedxsEwvfdBoHwfUsQCN+3BIHwfUsQCN+3BIHwfUsQuFy+Cdz9vlsgEL5vCTgCOAK4+z23AA1AAwACUP9ujwEagAYABKD+3R4DNAANAAgACAAIAAgACAAIAAgACAAIAAgACACGKU3SN1vX1qr7D752Q18z/9ff+vqJ55SduVz06274qlcVDemCZr/dvE1TP/1CAywVylZWq3FrJ7e65yOgcWuHylZWk7ZXAUoql6upp4u0PT8EpjufVXm6nsS9ChBSKbXs3k7int8G1m98UlV3N5O6VwGiENSyp5vUvQogSXWPb1D1Q+tI3qsAkpR5dRfJexag+uF1WvXYetKX411AZu9ORYFViNsrUHVPRvXPtCOA5x++efcOhVQKASwyM3xaV+fm885UrFmtdMcmBLDI3MSfOvPhJ7FzTT1dKllegQAWOX3oAy1M/5N3pqy2Rg1bOhDAIv9emtLokY9i5xq3dSpVswIBLDJ2tFdzf0zmnSmtqlRT94sIYJHs7BX9/vb7sXNrXtis8jvvQACLjH/8uS6Pns1/IcpSan5pOwJYJJfNaviNI7Fzqzc9pcrMXQhgkQt9xzX98695Z6KSoMyenQhgswZyGjpwOHasrq1VKx64DwEsMnmyXxe/+S52LvPKLgSwyuC+d2Jnah55ULWtjyKARaZ+HNDElyfiW2BvtxRFCGCR4QOHlctezTtz271rVf90GwJYZGZkVOc+7Yuda3l5h6LSUgQw2QJvvRe/Lm5IK/38RgSwyNz5iYLWxc09XQrlyxDAIgWti+tqtez2VQhgkULXxRwBhhk72qv5mHUxAhgmO3tFIwWsixHAMOO9X2h2bBwBvJJbWNDQ6+8igGcu9B3X9MBvCOC3BnIa2n8IATwzebJfF/u/RwDPDO07iACeufTDgCaOnUAAzwzvj18XI4BhZkZGde6zPgRw3QJvxq+LLXDNv3niX8fapH3wVEQDAAIAAgACAAIAAiAAIAAgACAAIAAgACAAIAC4FuBaa0NINtfLlAagAQABOAZc1j8NAAiAAEVWByS//mkAiBeAFrB79xfcAEhgM3yOAChcAFrA3t1/ww2ABLbCL+oIQAI74Rf9DIAENsK/qYdAJEh++Df9LgAJkh2+dJ3PBygGPlMgWcEv+u8BaIPkhb+oDUAbJCv4/1UAZFjaod9SAZCB4xQAAAAAlhj/AZ39Se1PyBaTAAAAAElFTkSuQmCC',
    'spotify': 'iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAYAAADDPmHLAAAC60lEQVR42u3b23nbMBCEUYkfa4iLiluKH5KWkqLiJpIGKEuUSGAvZwqQsJgfC4IYXi5ERERE1E7XkX/27cf3f6b8vj5//bmWAYDpsWG4Mr03DFfG9wZhYX4+HTnXV8b37gYL83t3g4X5vSFYmN8bgoX5vSFYmN8bgoX5vSFYTFdvLVZ/7y6wML83BLYAW4DV37kL6AA6AAFA+2+7DegAOgABQPtvuw3oADoAAYDaaq1e4N+fv1/+jbePdwB0MHrvb1cAY2X4cWPICMTK9HPGlwWGlfHnjjk6CCvje4OwMr43CGt144+Y8CPHFQ2EzQ8LZ9wFZDuvZ3y/sPUh6XQAXpnISO00Qx3hAHhm0jIcr6LWFQqAvZOU8SVLtBrDALBnYiq8bo1SbwgAHp2Mihcws2vfAiDkdXDV27eIdQ3tAPdWQOVr1whzMbUDMH9fvaPehkoENdeaYTWMPpOPGt/bx/v0e491tMlnFVwpETRyOwxzFxDJ8Kqnl62HQImgk8YnEdTI+K/GLBHUzPhsIEgENQdBImjwuCSCEp7XK4z31ilAIqhRHRJBgWGQCCpgfPQaJYISgCARVMj4aLVLBKlr7jFQKGTuXEgEJeoGEkE0RBJBE8cnERTM6L2/LRGU5Gzt9HL7IVAi6KTxSQQ1Mv6rMUsENTM+GwgSQc1BkAgaPC6JoITn9QrjvXUKkAhqVIdEUGAYJIIKGB+9RomgBCBIBBUyPlrtEkHqmnsMFAqZOxcSQYm6gUQQ9QGg2+qPVHeZRBAwEjwE0lylOQZSs2cAAgABgABAACAAEAAIAAQAAgABgABAYwHYujWi3LrlqQ6gAxAAbAMt278OQAAAwJOtg/K3fx2A7gOgC9Rd/Q93ABDUNN8WQI8DoAvUW/27OwAIapn/1BYAgjrmP/0MAIIa5r/0EAiC/Oa/fAoAQW7zL5cbn4c/I5+U5zL+8PcAukE+8w/tALpBLuNPBQAMsU0fCgAYbKdEREREFEz/AZxyCNL4h5MgAAAAAElFTkSuQmCC',
    'youtube': 'iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAYAAADDPmHLAAACDklEQVR42u3a0W3CQBQF0d2nVEOaIH9QMfmDJqAdUkEEMQ7y7j23gUie8TwnSmtmZmZmFrf+zh922u3vHvnjHW+XPo0AoG9bhg56tgwd+GwRCvzxtuaz7sBn16DAz65BgZ8tQYGfLUGBny1BgZ8tQYGfLUF5XNkrb392BQr8bAmcACfA259cAQVQACOA/MeeAQVQACOA/MeeAQVQgDF2uJ7RSv8GOFzPRPARqAZ+C1ADAhCBAM4CAdSAAEQggLNAADUgABEI4CwQQA0IQAQCOAsEUAMCEIEAzgIB1IAAakAANSAAEQjgLBBADQhABAI4CwRQAwIQgQDpZ4EA4TUgQLgIBAg/CwQIrwEBwkUgQPhZIEB4DT489u3s+/NLAcBvCgA8AYB3AsBXAOAJALwTAL4CAE8A4J0A8BUAeAIA7wSArwDAEwB4JwB8BQBeAcBXAOAJALwTAL4CAE8A4J0A8BUAeAIAH34CwA8tAPChAgAffALADy0A8KECAB98AsAPLQDwwQUA/40CHG+X7tHMtd+Y+n8ABTACOAOR+VcAIwABFqbDxs+/AthjAVRg3rf/6QKQYE74ToA9L4AKzPf2/7kAJJgL/qITQIJ54C/+BiDBHPBf+ggkwfjwX/4tgARjw2+ttdUAnnb7OxzjgF/97wBqMB78VQugBmOB/1cByLBt6G8VgAzOqZmZmZltbD9asxvl/W74HwAAAABJRU5ErkJggg==',
    'max': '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',
    'prime': 'iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAYAAADDPmHLAAACD0lEQVR42u3agU0CQRRF0ZkfK8DioAqsBarA4qAFrMCAy0p25p3XgMneu/evxtbMzMzMLG79nT9sd7zcPfLHu50PfRoBQN+2DB30bBk68NkiFPjjbc1n3YHPrkGBn12DAj9bggI/W4ICP1uCAj9bggI/W4LyuLJX3v7sChT42RI4AU6Atz+5AgqgAEYA+Y89AwqgAEYA+Y89AwqgAGPsetqjlf4NcD3tieAjUA38FqAGBCACAZwFAqgBAYhAAGeBAGpAACIQwFkggBoQgAgEcBYIoAYEIAIBnAUCqAEB1IAAakAAIhDAWSCAGhCACARwFgigBgQgAgHSzwIBwmtAgHARCBB+FggQXgMChItAgPCzQIDwGnx47NvZ59e3AoDfFAB4AgDvBICvAMATAHgnAHwFAJ4AwDsB4CsA8AQA3gkAXwGAJwDwTgD4CgC8AoCvAMATAHgnAHwFAJ4AwDsB4CsA8AQAPvwEgB9aAOBDBQA++ASAH1oA4EMFAD74BIAfWgDggwsA/hsFuJ0P3aOZa78x9f8ACmAEcAYi868ARgACLEyHjZ9/BbDHAqjAvG//0wUgwZzwnQB7XgAVmO/t/3MBSDAX/EUngATzwF/8DUCCOeC/9BFIgvHhv/xbAAnGht9aa6sB3B0vdzjGAb/63wHUYDz4qxZADcYC/68CkGHb0N8qABmcUzMzMzPb2H4AF0IbRCg2PkMAAAAASUVORK5CYII=',
    'teams': 'iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAYAAADDPmHLAAAB3klEQVR42u3YUS4DURiG4XNOugmWQXrDMpq5kMYyBCtALGVSsQn21LRRK5DWdNSc8z/PNUH/t98gJQAAwsmn/GLdot95yffrV11uJgBHn3YM2dFjx5AdPnYIxfHrM+ZrnR0+9hoUx4+9BsXxY0dQHD92BMXxY0dQHD92BMXxY0dQvFyxFe/+2CtQHD92BB4BHgHe/ZFXwAJYAARg/sM+BiyABUAA5j/sY8ACWAAEgAAQAAJAAAgAASAABIAAEAANm9X0zT48XqeLy7NJf4/r9TbdLt8tAAJAAAgAASAABIAAmJyq/hH0/PQx+HPv7q/SfH5+0MduNl9pefNmARAAAkAACAABIAAEgAAQAAJAAAgAASAABIAAEAACQAAIAAEgAASAABAAAkAACAABIAAEgAAQAALgP82i/KCvL5+ubQEQAAJAAAgAASAAASAABIAAEAACQABED6BfddlL05afbmoBLAAC8BgIOf8WAAEIYOB0UP/8WwD2B2AF2n33H7wAImjz+B4BHB6AFWjv3f/rBRBBW8cf9AgQQTvHH/w7gAjaOP5RvwSKoP7jH/1XgAjqPn5KKY12wG7R75yjnsOP/n8Aa1Df8UddAGtQ1+H/NAAxTPvoJw1ADB6nAABMzDe+15SYld8fbgAAAABJRU5ErkJggg==',
    'onedrive': 'iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAYAAADDPmHLAAACgElEQVR42u3c0VECMRSFYfbOlqA1aS1aj9aiNWkP+uT4IgMi7ubmfP+jw0CS8+ckAno4AAAAII5lyxe7eXj5sOSneX++X6YRQOhjy7AIPVuGRfDZIpTw+3HNtV4En90GJfzsNijhZ0tQws+WoISfLUEJP1uCEn62BGW5sim7P7sFSvjZEjgCHAF2f3ILaAANAAKo/9hjQANoABBA/cceAxpAA4AAIAAIAAIgjdUSfPP2dHfyMbePrwRIC/3Y42eQYRX6dZ6nqwwl/LGfVwM0CujrNTq1QQk/uw1K+NkSlPCzJSjhZ0tQws+WoISfPS6fBYRTdn/2+DSABrD7k8epATSA3Z88Xg2gAZBM64+Du34GTwCBH96e7ob43sAqeHeAoYOfOfwR5rZamHHmuseRUMLPnnuNNHln/fYSlF2fLUEJP1uCEn62BN4KDpeg7P5sCUr42TgCwlug7H4NAALY/anHgAbQACCA+icAMu8BBNAAIAAIAAKAACAACPAfzPZv1gkAAmB7rt2k1Xnw0ADoJoAW0AAYaPPULBNBswYggSMAA2yYmnFSaNQAJNh3jWr2CQq/yR3g9vGVCDtsjEqctPAH/y0gvQ22nHuNvhBpImw93+qyKAki7DHHtfMC/eavZPYW6NhY9x7X8tMPbx5ePlzD5uP9+X456wj46YGYL/w2dwCEXwKxgwCOgfnrXwOAAAS4sDrQv/41AE4LoAXm3f1nNwAJ5gzfEYDzBdAC8+3+XzcACeYK/6IjgATzhH/xHYAEc4T/p0sgCfqH/+ffAkjQO/zD4cg3gi7Bt4h6BX/19wG0Qb/wr9oA2qBX8P8qABnGDn1TAcjgOAUAAMBgfAL6Mx3l6Ee1fwAAAABJRU5ErkJggg==',
    'kids': 'iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAYAAADDPmHLAAAChklEQVR42u3bQU7DQBBEUXs054ANHJEcAo4IG7hIWEVCSIlN4mC769UFHLl+/x4nzjCIiIiISFzG/7zY5+vT0S2fzuPhYywDgNK3DcOo9GwYRsVng9CUv78sea9HxWfboCk/2wZN+dkQNOVnQ9CUnw1BU342BE352RA0tys7zfRnW6ApPxsCK8AKMP3JFog3wMPLOwMIACL1f5r+6ha41CUDMIDdn3wWaE7/2U8DVoAVQP/Ja4ABGEAAQP+xa4ABGMD0J1uAARhAAED/sWuAARhAAED/sWuAARjA9CdbgAEYQABA/7FrgAEYQABA/7FrgAEYwPQnW4ABwtNN/nXX+Hp7BkBK6VPX3TMMXfHZVuhKz7ZCV3y2Fbris0HoSs9eD13x2Vbois8GoSs9ez10xWdboSs92wpd8dlWuBsApw8LhOXu5S5XwM8PD4ZtlL7aIZAVtlP8qo+BrLBu6asDwArrF78ZABJB8FtA4Hrwa2CoFbwPEAqCN4IC14N3AkOt4K3gQCv4X0CoFaoUf4q/hoWnJAD3mtJq088AUheApae14vQzgAAAAIWzlLar6p8BBAAAKJ5b9V1Z/wwgGQBcO8XVp58BBAAACMlfdZ6gfwYQAAAgKHO1nqJ/BpA8AKamO2n6GUAAAIDAnNN8mv7PAvB4+BjNRq2c69QKsAIy81v3ifq/CIA1UF//8SvgNPWp0+8MIMOk5j9fn45uU039M4BMA+AwWHf6ZxsABDXLtwJkPgAsUG/6/2wAENQq/6oVAII65V99BgBBjfJvOgSCYP/l3/wUAIJ9lz8MM74KnhtfGe+r+MW/B2CD/ZW/qAHYYF/F3xUAMGy79H8FAAzWqYiIiIhsLN8J3z6wyr7y9AAAAABJRU5ErkJggg==',
    'update': 'iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAYAAADDPmHLAAADT0lEQVR42u2dUW6kMBBEocWhNlfaKHuYHc1eKXurzVeiaMUIBrpNV/crKV9JwLiey8YYPE0IIYQQQqid5pEn+/Hz9z+qfFt///yaywCA6blhmDG9NwwzxvcGwTBfT551PWN87zQwzO+dBob5vSEwzO8NgWF+bwgM83tDYJjfGwKjunrLaP29U8AwvzcEdAF0AbT+zilAApAACACI/7bdAAlAAiAAIP7bdgMkAAmAOmvpdLHv97fdf/vyegs5f8RxAcDB8K3/9TLu+3EzwLBg+nXGZYBhrnAXEGV6RFexp6xRMKwtITdafL7zv9/fvn7oApIav1aWqIFjZDIY5uuUKyIZTM34rObvLaNHK/ZMAqPVa5XXuxswzO9d7qVbJe5pQZ7n9Jz9ixgELtXNP1Jp///P2XJ4QBA1N2BVzX95vbm2vLPHOnM7FzlLaNXM9zTe+9gZxwRlngWMnEv/PNcIQ6Ovyyq0/qsepESfd8R1GeaPMenZ7mPUdUk/DMqyuGKrHGu/z1J2U2392VbWPCqPx21oeQDUzV8r19E7htHXJncXkNV8j/JdcW2sCm4O8+UAXL1StzsMJEDzJDAqqfd1XQqA6nP+SjJaCQAgAEAAQP8PAPT/AIAAAAEAAgAEAAgAEAAgAEAAcJmYMSwKADN8JAACAAQAjAP6AsA4gAQgBQAAtQbgmW6AFCABUHcA1L8UCgAOdwMK3wpWASFNAqhD8Kg82SGQHgNkqdytcmSGIBUARyaGVDaMyNolpEsAJQgq3JaW+VBk5K4dlecjUo4Bzn6ONXLnsLOfsQWAQZXlCYLHsbI++Eq/bZz6fgGZzF/bNk5i30DlPjdTy5fdN1B13YBCuflIVPPyLoqVmrlLUANVcipY4VvBKpKdCMqUBsprG+UXhKhsGEECDDKhwj4+AJAQhqpL2JepsM5sANnlnYVlaiReRCk4CEQBAKzNGSNtPfKUBCABEADQDbSMfxIAAQAAHIwOpB//JADaBoAUqNv6dycAENQ0ny4A7QeAFKjX+p9OACCoZf6hLgAI6ph/eAwABDXMPzUIBAJ980/fBQCBtvnT9ODl0CPK9kIpxg9IANJA23zXBCANtIwPBQAYcps+FABgoDtFCCGEEELJ9AFdBan9Hnog7wAAAABJRU5ErkJggg==',
    'support': 'iVBORw0KGgoAAAANSUhEUgAAAIAAAACACAYAAADDPmHLAAACBElEQVR42u3agXnCIBRF4eR9Wc7uYldoukLdpR3PTlBN1Shw/7OAgXt4PJBpAgAAQBzzM3/scFzPpvw6P6d1HkYAobctwyz0bBlmwWeLUMLvj0fO9Sz47GpQws+uBiX8bAlK+NkSlPCzJSjhZ0tQws+WoExXNmX1Z1eBEn62BLYAW4DVn1wFlhY/+vvrY9hA3t4/m/qeRfCvGWMrIlQr5T8h/FeN91KWZeVnj7tMQvb4S/effRooqz+7CrgICocABAABQAAQAAQAAUAAEAAEAAFAAIzN0tPHtvae7hK9/NOpAtgCQAAQAJpAjZUKAAKAACAACAACgAAgAAgAAoAAIAAGw4ugnfAiCAQAAUAAaALDGisVAAQAAUAAEAAEAAFAABAABAABQAC0ghdBO+FFEAgAAoAA0ASGNVYqAAgAAoAAIAAIAAKAACAACIC28B5gJ7wHAAFAABAAmsCwxkoFQN8C/JzW2bFurOPtX5mqACrA+Panr/6bBHjWNpAswbPGfSnLshKyx7u0OCkjH/daE/1qmT8c17NWqV+ubeVOAU4B9xmEflf/5gpAgjHDtwVguwCqwHir/98VgARjhX/TFkCCccK/uQcgwRjh39UEkqD/8O8+BZCg7/CnacNV8FZcGfcV/MPvAVSD/sJ/aAVQDfoKflcByNB26E8VgAy2UwAAADTGL95uvH+mAZniAAAAAElFTkSuQmCC',
}

# BEGIN TABLETOS_NATIVE_APP_CATALOG_V1
import base64, json, os, re, shutil, struct, subprocess, sys, tempfile
from pathlib import Path

CATALOG_MARK='X-TabletOS-AppCatalog=1'
CATALOG_NATIVE={
 'youtube':('/usr/bin/tabletos-launcher --aurora-tube','/usr/bin/tabletos-launcher'),
 'kids':('/usr/bin/tabletos-kids','/usr/bin/tabletos-kids'),
 'update':('/usr/bin/tabletos-update-ui','/usr/bin/tabletos-update-ui'),
 'support':('/usr/local/bin/tabletos-support','/usr/local/bin/tabletos-support'),
}
CATALOG_SCHEMA=('mobi.phosh.shell','sm.puri.phosh')
CATALOG_ID=re.compile(r'[A-Za-z0-9._+-]{1,160}\.desktop\Z')


def catalog_png(key):
    data=base64.b64decode(CATALOG_ICONS[key],validate=True)
    if data[:8]!=b'\x89PNG\r\n\x1a\n' or struct.unpack('>II',data[16:24])!=(128,128):
        raise ValueError('Invalid catalog PNG: '+key)
    return data


def catalog_entry(row, icon):
    key,name,url,categories=row
    if not re.fullmatch(r'[a-z0-9-]+',key):raise ValueError('Invalid desktop ID')
    if url:
        from urllib.parse import urlsplit
        p=urlsplit(url)
        if p.scheme!='https' or not p.hostname or p.username or p.password or re.search(r'[\s%"\\]',url):raise ValueError('Invalid web address')
        command='/usr/bin/tabletos-web --url '+url
        try_exec='/usr/bin/tabletos-web'
    else:command,try_exec=CATALOG_NATIVE[key]
    icon=str(icon)
    if not icon.startswith('/') or any(ord(c)<32 or c=='\\' for c in icon):raise ValueError('Invalid icon path')
    return ('[Desktop Entry]\nType=Application\nName='+name+'\nComment=TabletOS - '+('aplikacja internetowa (Brave)' if url else 'aplikacja systemowa')+'\nExec='+command+'\nTryExec='+try_exec+'\nIcon='+icon+'\nTerminal=false\nCategories='+categories+'\nX-Purism-FormFactor=Workstation;Mobile;\n'+CATALOG_MARK+'\n').encode()


def catalog_paths(data):
    # XDG data directory, not /usr/share package-owned files.
    data=Path(data)
    return data/'applications',data/'tabletos'/'app-icons'


def catalog_safe_dir(path, owner):
    path=Path(path)
    if path.is_symlink():raise RuntimeError('Refusing symbolic directory: '+str(path))
    if not path.exists():path.mkdir(parents=True,exist_ok=True)
    if not path.is_dir() or path.stat().st_uid!=owner:raise RuntimeError('Unexpected directory owner: '+str(path))
    return path


def catalog_write(path, data):
    if path.is_symlink():raise RuntimeError('Refusing symbolic file: '+str(path))
    if path.exists() and (not path.is_file() or path.stat().st_uid!=os.geteuid()):raise RuntimeError('Unexpected file owner: '+str(path))
    if path.exists() and path.read_bytes()==data:return False
    fd,tmp=tempfile.mkstemp(prefix='.tabletos-app-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:f.write(data)
        os.chmod(tmp,0o644);os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
    return True


def catalog_install(data, icon_base=None):
    """Install exactly our entries. Never overwrite an unrelated local desktop entry."""
    data=Path(data)
    owner=os.geteuid()
    if not data.is_absolute():raise ValueError('Absolute XDG data directory required')
    catalog_safe_dir(data,owner)
    apps,icons=catalog_paths(data)
    catalog_safe_dir(data/'tabletos',owner)
    catalog_safe_dir(apps,owner);catalog_safe_dir(icons,owner)
    target=Path(icon_base) if icon_base is not None else icons
    result={'schema':1,'installed':[],'unchanged':[],'conflicts':[]}
    for row in CATALOG_ROWS:
        key=row[0];desktop=apps/('tabletos-'+key+'.desktop');image=icons/('tabletos-'+key+'.png')
        entry=catalog_entry(row,target/image.name);png=catalog_png(key)
        if desktop.is_symlink() or image.is_symlink():result['conflicts'].append(desktop.name);continue
        if desktop.exists():
            if not desktop.is_file() or desktop.stat().st_uid!=owner or CATALOG_MARK not in desktop.read_text(errors='replace').splitlines():
                result['conflicts'].append(desktop.name);continue
        if image.exists() and (not image.is_file() or image.stat().st_uid!=owner or (not desktop.exists() and image.read_bytes()!=png)):
            result['conflicts'].append(desktop.name);continue
        changed=catalog_write(image,png)
        changed=catalog_write(desktop,entry) or changed
        result['installed' if changed else 'unchanged'].append(desktop.name)
    return result


def catalog_command(args, timeout=5):
    try:
        p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf-8',errors='replace',timeout=timeout,env={**os.environ,'LC_ALL':'C'})
        return p.returncode,p.stdout[-262144:]
    except subprocess.TimeoutExpired as e:
        raw=e.stdout or b''
        return -2,raw.decode('utf-8','replace')[-262144:] if isinstance(raw,bytes) else raw[-262144:]
    except OSError:return -1,''


def catalog_filter(show_all=False):
    for schema in CATALOG_SCHEMA:
        rc,keys=catalog_command(['gsettings','list-keys',schema])
        if rc!=0 or 'app-filter-mode' not in keys.splitlines():continue
        rc,old=catalog_command(['gsettings','get',schema,'app-filter-mode'])
        if rc!=0:continue
        result={'schema':schema,'before':old.strip(),'changed':False}
        if show_all:
            rc,_=catalog_command(['gsettings','set',schema,'app-filter-mode','[]'])
            rc2,now=catalog_command(['gsettings','get',schema,'app-filter-mode'])
            result['after']=now.strip();result['changed']=rc==0 and rc2==0 and now.strip() in ('[]','@as []') and now.strip()!=old.strip()
            result['status']='pass' if rc==0 and rc2==0 and now.strip() in ('[]','@as []') else 'failed'
        return result
    return {'status':'schema-unavailable'}


def catalog_user_data():
    p=Path(os.environ.get('XDG_DATA_HOME') or Path.home()/'.local/share')
    if not p.is_absolute():raise RuntimeError('Invalid XDG_DATA_HOME')
    return p


def catalog_device(require_browser=True):
    if os.geteuid()==0:raise RuntimeError('Run as desktop user, without sudo')
    base=Path('/usr/share/tabletos')
    if (base/'distribution-suite').read_text().strip()!='forky' or (base/'image-version').read_text().strip() not in ('0.7.0','0.7.1'):
        raise RuntimeError('Only TabletOS Forky 0.7 is supported')
    if require_browser:
        if not (shutil.which('brave-browser') or shutil.which('brave-browser-stable')):raise RuntimeError('Brave is not installed')
        router=Path('/usr/bin/tabletos-web')
        if not os.access(router,os.X_OK):raise RuntimeError('Missing TabletOS web router')
        if "brave=shutil.which('brave-browser')" not in router.read_text():raise RuntimeError('First update to the Brave-aware Slim shell 0.7.19 or newer')


def catalog_apply_user():
    catalog_device()
    result=catalog_install(catalog_user_data())
    result['filter']=catalog_filter(True)
    return result


# Run GTK separately: a broken loader must never take down the support UI.
# Look up all visible desktop IDs, decode up to 60 icons, prioritize TabletOS.
CATALOG_SCAN=r'''
import json,re,sys
import gi
gi.require_version('Gtk','3.0')
from gi.repository import Gtk,Gio,GLib
ok,_=Gtk.init_check([])
if not ok:print(json.dumps({'status':'no-graphical-session'}),flush=True);sys.exit(2)
theme=Gtk.IconTheme.get_default()
apps=[]
for a in Gio.AppInfo.get_all():
    ident=a.get_id() or ''
    if re.fullmatch(r'[A-Za-z0-9._+-]{1,160}\.desktop',ident) and a.should_show():apps.append((ident,a))
apps.sort(key=lambda t:(not t[0].startswith('tabletos-'),t[0]))
print(json.dumps({'visible_desktop_entries':len(apps),'decode_limit':60}),flush=True)
for i,(ident,a) in enumerate(apps[:160]):
    row={'id':ident,'status':'unknown'}
    try:
        icon=a.get_icon()
        if not icon:row['status']='no-icon-metadata'
        else:
            info=theme.lookup_by_gicon(icon,48,Gtk.IconLookupFlags.FORCE_SIZE)
            if info is None:row['status']='icon-not-found'
            elif i>=60:row['status']='lookup-ok-not-decoded'
            else:
                pixbuf=info.load_icon()
                row['status']='pass' if pixbuf and pixbuf.get_width()>0 else 'decode-failed'
    except Exception as e:row['status']='decode-failed';row['error_type']=type(e).__name__
    print(json.dumps(row),flush=True)
'''


def catalog_report():
    result={'schema':1,'filter':catalog_filter(),'expected_ids':['tabletos-'+row[0]+'.desktop' for row in CATALOG_ROWS], 'note':'Desktop IDs only; no URLs, full paths, private files or browser profile data. should_show is not Phosh mobile filtering.'}
    rc,raw=catalog_command(['/usr/bin/python3','-c',CATALOG_SCAN],45)
    result['scan_rc']=rc;result['rows']=[];result['scan_metadata']={}
    for line in raw.splitlines():
        try:row=json.loads(line)
        except (ValueError,TypeError):continue
        if not isinstance(row,dict):continue
        if CATALOG_ID.fullmatch(str(row.get('id',''))):result['rows'].append(row)
        elif 'visible_desktop_entries' in row or row.get('status')=='no-graphical-session':result['scan_metadata']=row
    seen={x['id'] for x in result['rows']}
    result['catalog_not_seen_in_scan']=[x for x in result['expected_ids'] if x not in seen]
    result['scan_complete']=rc==0
    return result


def catalog_report_file():
    rc,folder=catalog_command(['xdg-user-dir','DOWNLOAD'])
    folder=Path(folder.strip()) if rc==0 and folder.strip().startswith('/') else Path.home()/'Downloads'
    folder.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix='TabletOS-AppCatalog-',suffix='.json',dir=folder)
    with os.fdopen(fd,'w') as f:json.dump(catalog_report(),f,indent=2,ensure_ascii=False);f.write('\n')
    return name


def catalog_install_root(root):
    root=Path(root).resolve()
    if os.geteuid()!=0 or root==Path('/') or (root/'usr/share/tabletos/distribution-suite').read_text().strip()!='forky' or (root/'usr/share/tabletos/image-version').read_text().strip()!='0.7.1':
        raise RuntimeError('Fresh disposable Forky rootfs only')
    # Local XDG entries shadow the package desktop IDs without modifying package files.
    local=root/'usr/local/share'
    for part in ('usr','usr/local','usr/local/share'):
        if (root/part).is_symlink():raise RuntimeError('Unexpected symlink in target path')
    result=catalog_install(local,'/usr/local/share/tabletos/app-icons')
    if result['conflicts']:raise RuntimeError('Fresh catalog collision: '+str(result['conflicts']))
    # Default to all installed apps for this tablet; do not override existing user dconf.
    rc,keys=catalog_command(['chroot',str(root),'gsettings','list-keys','mobi.phosh.shell'])
    if rc!=0 or 'app-filter-mode' not in keys.splitlines():raise RuntimeError('Unexpected Forky Phosh schema')
    schemas=root/'usr/share/glib-2.0/schemas'
    if schemas.is_symlink() or not schemas.is_dir():raise RuntimeError('Unexpected schema directory')
    override=schemas/'99-tabletos-app-grid.gschema.override'
    expected=b"[mobi.phosh.shell]\napp-filter-mode=[]\n"
    if override.exists() and override.read_bytes()!=expected:raise RuntimeError('Conflicting app filter override')
    catalog_write(override,expected)
    subprocess.run(['chroot',str(root),'glib-compile-schemas','--strict','/usr/share/glib-2.0/schemas'],check=True)
    actual=subprocess.check_output(['chroot',str(root),'env','GSETTINGS_BACKEND=memory','gsettings','get','mobi.phosh.shell','app-filter-mode'],text=True).strip()
    if actual not in ('[]','@as []'):raise RuntimeError('App grid default not verified: '+actual)
    print('PASS: '+str(len(CATALOG_ROWS))+' native desktop entries and PNG icons; all-app grid default verified')
    return result

# TABLETOS_APP_CATALOG_LIBRARY_END
if __name__=='__main__':
    import argparse
    p=argparse.ArgumentParser();g=p.add_mutually_exclusive_group(required=True);g.add_argument('--root');g.add_argument('--apply-device',action='store_true');g.add_argument('--report',action='store_true')
    a=p.parse_args()
    try:
        if a.root:catalog_install_root(a.root)
        elif a.apply_device:
            r=catalog_apply_user();print(json.dumps(r,indent=2));print('Report:',catalog_report_file())
        else:catalog_device(False);print('Report:',catalog_report_file())
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as e:sys.exit('TabletOS catalog: '+str(e))

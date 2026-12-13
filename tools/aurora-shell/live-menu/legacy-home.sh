#!/bin/sh
# System autostart only. Manual launch of Aurora tools remains available.
version=$(/usr/bin/dpkg-query -W -f='${db:Status-Status} ${Version}' phosh 2>/dev/null || true)
if [ "$version" = 'installed 0.59.0-1+tabletosaurora080.2' ]; then
    exit 0
fi
exec /usr/bin/tabletos-launcher --home

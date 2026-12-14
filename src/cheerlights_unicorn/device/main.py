# Runs on power-up. Installed by cheerlights-unicorn (https://github.com/cheerlights/cheerlights-unicorn).
import watch

watch.start()  # first, so it also covers a stop while the rest loads

import app  # noqa: E402

app.main()

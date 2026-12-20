# The Family Front Page

1. Put this folder in a new GitHub repo (private is fine).
2. Connect the repo to Netlify (New site > Import from Git; no build command, publish directory ".").
3. Optional: add a repo secret ANTHROPIC_API_KEY so Claude writes short original summaries.
   Without it, the site shows the publishers' own short standfirsts.
4. The GitHub Action refreshes data/news.json every 30 minutes and Netlify republishes automatically.

Customise: edit FEEDS (sources), LIKE (topics you want more of) and HIDE (rubbish words) at the top of fetch_news.py.
Run locally: python3 fetch_news.py && python3 -m http.server

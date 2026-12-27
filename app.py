import os
import json
import random
import threading
import time
import requests
from openrouter import OpenRouter
from playwright.sync_api import sync_playwright
from slack_bolt import App
from slack_bolt.adapter.socket_mode import SocketModeHandler
from dotenv import load_dotenv

load_dotenv()

app = App(token=os.environ["SLACK_BOT_TOKEN"])
gifts_url = f'{os.environ["FIREBASE_URL"].rstrip("/")}/gifts.json'
tree_url = "https://nploc102.github.io/decorate-my-tree/"
seen = set()

@app.event("member_joined_channel")
def joined(event, say):
    if event["channel"] == os.environ["SLACK_CHANNEL"]:
        say(f'Hooray <@{event["user"]}>! Christmas is over :cryin: Hmm, **happy new year** :fireworksdark: :firework_loaded_crossbow:')

@app.command("/gimme-my-id")
def me(ack, respond, command):
    ack()
    respond(f':slack: Here is your *Slack ID*: `{command["user_id"]}`')

@app.command("/fortune-cookie")
def cookie(ack, respond, command):
    ack()
    respond(f':cat-derp: <@{command["user_id"]}> is opening the wrapper and smelling the cookie...')
    client = OpenRouter(
        api_key=os.environ["HACKCLUB_AI_API"],
        server_url="https://ai.hackclub.com/proxy/v1"
    )
    response = client.chat.send(
        model="deepseek/deepseek-v4.1-flash-1214",
        messages=[
            {"role": "user", "content": "Write a single creative fortune cookie message. Output only the message text, with no quotes, intro, or extra formatting."}
        ],
        stream=False
    )
    respond(f':fortune_cookie: <@{command["user_id"]}> *cracked* the fortune cookie and saw: _{response.choices[0].message.content}_')

@app.command("/hang-ornaments")
def xmas_tree(ack, respond, command):
    ack()
    msg = command["text"].strip()
    if not msg:
        respond(":bean_no: U forgot to leave me a message!")
        return

    name = command["user_name"][:30]
    buttons = []
    for color in ["blue", "red", "yellow"]:
        payload = json.dumps({
            "name": name,
            "message": msg[:200],
            "picture": f"./assets/{color}.svg"
        })
        buttons.append({
            "type": "button",
            "text": {
                "type": "plain_text",
                "text": f":{color}-christmas-ornament: {color.capitalize()}",
                "emoji": True
            },
            "action_id": f"pick_{color}",
            "value": payload
        })

    respond(
        text="Pick a Christmas ornament!",
        blocks=[
            {
                "type": "section",
                "text": {"type": "mrkdwn", "text": ":mhm: Which *Christmas ornament* do u want?"}
            },
            {
                "type": "actions",
                "elements": buttons
            }
        ]
    )

@app.action("pick_blue")
@app.action("pick_red")
@app.action("pick_yellow")
def pick_ornament(ack, respond, action):
    ack()
    data = json.loads(action["value"])
    gift = {
        "name": data["name"],
        "message": data["message"],
        "picture": data["picture"],
        "x": random.randint(25, 75),
        "y": random.randint(25, 80)
    }

    res = requests.post(gifts_url, json=gift, timeout=5)
    res.raise_for_status()
    seen.add(res.json()["name"])
    respond(
        replace_original=True,
        text=f':christmasparrot: Hung your ornament on the tree with *"{gift["message"]}"* - <{tree_url}|view it>'
    )

@app.command("/view-the-tree")
def view_tree(ack, respond, command):
    ack()
    respond(":blobby-camera: *Snapping a photo* of the tree... :loading: _It may take up to a minute!_")

    def capture():
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={"width": 600, "height": 900})
            page.goto(tree_url, wait_until="networkidle")
            page.wait_for_timeout(1500)
            img = page.locator("#tree").screenshot()
            browser.close()

        app.client.files_upload_v2(
            channel=command["channel_id"],
            content=img,
            filename="tree.png",
            title="Decorate My Tree",
            initial_comment=f':advent-tree: Here is the tree *right now*! <{tree_url}|visit it>'
        )

    threading.Thread(target=capture, daemon=True).start()

def watch_tree():
    seen.update((requests.get(gifts_url, timeout=5).json() or {}).keys())
    while True:
        time.sleep(5)
        data = requests.get(gifts_url, timeout=5).json() or {}
        for key, gift in data.items():
            if key in seen:
                continue
            seen.add(key)
            app.client.chat_postMessage(
                channel=os.environ["SLACK_CHANNEL"],
                text=f':roo-gift: *{gift["name"]}* just left a bless on the tree!\n> {gift["message"]}'
            )

if __name__ == "__main__":
    threading.Thread(target=watch_tree, daemon=True).start()
    SocketModeHandler(app, os.environ["SLACK_APP_TOKEN"]).start()
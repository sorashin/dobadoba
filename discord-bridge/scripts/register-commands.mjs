// Discord のスラッシュコマンドをサーバー（ギルド）に登録する。最初に1回、コマンドを変えたらもう1回。
//
//   DISCORD_APP_ID=... DISCORD_BOT_TOKEN=... DISCORD_GUILD_ID=... node scripts/register-commands.mjs
//
// Bot Token はここで使うだけ。Worker には入れない（Worker は公開鍵で署名を確かめるだけ）。
const { DISCORD_APP_ID, DISCORD_BOT_TOKEN, DISCORD_GUILD_ID } = process.env;
if (!DISCORD_APP_ID || !DISCORD_BOT_TOKEN || !DISCORD_GUILD_ID) {
  console.error('DISCORD_APP_ID / DISCORD_BOT_TOKEN / DISCORD_GUILD_ID を指定してください');
  process.exit(1);
}

const STRING = 3;
const SUB_COMMAND = 1;
const NUMBER = 10;

const commands = [
  {
    name: 'doba',
    description: 'サイトの変更を Claude に依頼（GitHub に公開の Issue ができます。個人情報は書かない）',
    options: [
      {
        type: STRING,
        name: '依頼',
        description: '何をどう変えたいか（例: トップのキャッチコピーを「〇〇」に変えて）',
        required: true,
        max_length: 4000,
      },
    ],
  },
  {
    name: 'doba-credit',
    description: 'Claude API のクレジット残量',
    options: [
      { type: SUB_COMMAND, name: 'show', description: '残量（概算）を見る' },
      {
        type: SUB_COMMAND,
        name: 'set',
        description: 'Console の Billing で見た現在の残高を基準として登録する（管理者のみ）',
        options: [{ type: NUMBER, name: '金額', description: 'USD', required: true, min_value: 0 }],
      },
      {
        type: SUB_COMMAND,
        name: 'add',
        description: 'クレジットを買い足したら記録する（管理者のみ）',
        options: [{ type: NUMBER, name: '金額', description: 'USD', required: true, min_value: 0 }],
      },
    ],
  },
];

const res = await fetch(`https://discord.com/api/v10/applications/${DISCORD_APP_ID}/guilds/${DISCORD_GUILD_ID}/commands`, {
  method: 'PUT',
  headers: { Authorization: `Bot ${DISCORD_BOT_TOKEN}`, 'Content-Type': 'application/json' },
  body: JSON.stringify(commands),
});
const text = await res.text();
if (!res.ok) {
  console.error('登録に失敗しました', res.status, text);
  process.exit(1);
}
console.log('登録しました:', JSON.parse(text).map((c) => c.name).join(', '));

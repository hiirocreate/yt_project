// Cloudflare Worker: スケジュールとジョブ起動のみ。動画レンダリングはここで行わない。
export interface Env { APP_URL: string; CRON_SECRET: string }
export default {
  async scheduled(_e: unknown, env: Env) {
    await fetch(`${env.APP_URL}/api/cron/tick`, { method: "POST", headers: { Authorization: `Bearer ${env.CRON_SECRET}` } });
  },
};

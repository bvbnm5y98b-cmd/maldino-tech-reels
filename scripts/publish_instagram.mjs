#!/usr/bin/env node
/**
 * Zero-dependency Instagram Graph API Reels publisher (Node 22 native fetch).
 *
 * Required env vars (unless --dry-run is passed):
 *   IG_USER_ID        Instagram Business/Creator account ID
 *   IG_ACCESS_TOKEN   Long-lived or System User access token (instagram_content_publish)
 *   VIDEO_URL         Publicly reachable direct HTTPS URL to the MP4 file
 *
 * Optional env vars / flags:
 *   CAPTION           Reel caption text (or --caption-file out/caption.txt)
 *   SHARE_TO_FEED     "true" (default) or "false"
 *   GRAPH_VERSION     "v21.0" (default)
 *   --dry-run         Validate inputs & print API calls without publishing
 */
import fs from 'node:fs';
import path from 'node:path';

const args = process.argv.slice(2);
const DRY_RUN = args.includes('--dry-run');
const getArg = (name) => {
  const i = args.indexOf(name);
  return i !== -1 ? (args[i + 1] || '').trim() : '';
};

const GRAPH_VERSION = process.env.GRAPH_VERSION || 'v21.0';
const BASE = `https://graph.facebook.com/${GRAPH_VERSION}`;
const IG_USER_ID = (process.env.IG_USER_ID || '').trim();
const IG_ACCESS_TOKEN = (process.env.IG_ACCESS_TOKEN || '').trim();
const VIDEO_URL = (process.env.VIDEO_URL || getArg('--video-url')).trim();
const SHARE_TO_FEED = (process.env.SHARE_TO_FEED || 'true').toLowerCase() !== 'false';

let CAPTION = process.env.CAPTION || '';
const captionFile = getArg('--caption-file');
if (!CAPTION && captionFile && fs.existsSync(captionFile)) {
  CAPTION = fs.readFileSync(captionFile, 'utf8').trim();
}

function sleep(ms) {
  return new Promise(r => setTimeout(r, ms));
}

async function graphPost(endpoint, params) {
  const url = new URL(`${BASE}${endpoint}`);
  const body = new URLSearchParams(params);
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body,
  });
  const data = await res.json();
  if (!res.ok || data.error) {
    throw new Error(`Graph API POST ${endpoint} failed (${res.status}): ${JSON.stringify(data.error || data)}`);
  }
  return data;
}

async function graphGet(endpoint, params) {
  const url = new URL(`${BASE}${endpoint}`);
  for (const [k, v] of Object.entries(params)) {
    url.searchParams.set(k, v);
  }
  const res = await fetch(url);
  const data = await res.json();
  if (!res.ok || data.error) {
    throw new Error(`Graph API GET ${endpoint} failed (${res.status}): ${JSON.stringify(data.error || data)}`);
  }
  return data;
}

async function main() {
  if (DRY_RUN) {
    console.log('=== DRY RUN — Instagram Reels Publish ===');
    console.log(`Graph API:     ${BASE}`);
    console.log(`IG_USER_ID:    ${IG_USER_ID ? '[SET]' : '[NOT SET]'}`);
    console.log(`ACCESS_TOKEN:  ${IG_ACCESS_TOKEN ? '[SET]' : '[NOT SET]'}`);
    console.log(`VIDEO_URL:     ${VIDEO_URL || '(will use GitHub Release public URL)'}`);
    console.log(`SHARE_TO_FEED: ${SHARE_TO_FEED}`);
    console.log(`CAPTION (${CAPTION.length} chars):\n${CAPTION.slice(0, 260)}${CAPTION.length > 260 ? '...' : ''}`);
    console.log('DRY RUN OK: No request sent to Instagram.');
    if (process.env.GITHUB_OUTPUT) {
      fs.appendFileSync(process.env.GITHUB_OUTPUT, 'media_id=DRY_RUN\n');
    }
    return;
  }

  if (!IG_USER_ID || !IG_ACCESS_TOKEN) {
    throw new Error('Missing IG_USER_ID or IG_ACCESS_TOKEN environment variables.');
  }
  if (!VIDEO_URL || !/^https?:\/\//i.test(VIDEO_URL)) {
    throw new Error(`VIDEO_URL must be a public HTTP(S) URL. Got: "${VIDEO_URL}"`);
  }

  console.log(`1/3 Creating Reel media container for IG user ${IG_USER_ID}...`);
  const createRes = await graphPost(`/${IG_USER_ID}/media`, {
    media_type: 'REELS',
    video_url: VIDEO_URL,
    caption: CAPTION,
    share_to_feed: SHARE_TO_FEED ? 'true' : 'false',
    access_token: IG_ACCESS_TOKEN,
  });
  const containerId = createRes.id;
  console.log(`    Container created: ${containerId}`);

  console.log('2/3 Waiting for Instagram to process the video...');
  let statusCode = 'IN_PROGRESS';
  const maxAttempts = 36; // up to ~6 minutes
  for (let attempt = 1; attempt <= maxAttempts; attempt++) {
    await sleep(10000);
    const statusRes = await graphGet(`/${containerId}`, {
      fields: 'status_code,status',
      access_token: IG_ACCESS_TOKEN,
    });
    statusCode = statusRes.status_code || 'UNKNOWN';
    console.log(`    [${attempt}/${maxAttempts}] status_code=${statusCode}`);
    if (statusCode === 'FINISHED') break;
    if (statusCode === 'ERROR' || statusCode === 'EXPIRED') {
      throw new Error(`Instagram video processing failed: ${JSON.stringify(statusRes)}`);
    }
  }
  if (statusCode !== 'FINISHED') {
    throw new Error(`Timed out waiting for Reel container ${containerId} (last status: ${statusCode}).`);
  }

  console.log('3/3 Publishing Reel...');
  const pubRes = await graphPost(`/${IG_USER_ID}/media_publish`, {
    creation_id: containerId,
    access_token: IG_ACCESS_TOKEN,
  });
  const mediaId = pubRes.id;
  console.log(`SUCCESS! Published Reel media ID: ${mediaId}`);

  // Best-effort permalink fetch
  try {
    const meta = await graphGet(`/${mediaId}`, {
      fields: 'permalink',
      access_token: IG_ACCESS_TOKEN,
    });
    if (meta.permalink) {
      console.log(`Permalink: ${meta.permalink}`);
    }
  } catch {}

  if (process.env.GITHUB_OUTPUT) {
    fs.appendFileSync(process.env.GITHUB_OUTPUT, `media_id=${mediaId}\n`);
  }
}

main().catch(err => {
  console.error(err.message || err);
  process.exit(1);
});

#!/usr/bin/env node
/**
 * Marks a topic as posted in topics.json after Instagram Graph API confirms publish.
 * Usage: node scripts/mark_posted.mjs --topic abs --media-id 1791234567890
 */
import fs from 'node:fs';
import path from 'node:path';

const args = process.argv.slice(2);
const getArg = (name) => {
  const i = args.indexOf(name);
  return i !== -1 ? (args[i + 1] || '').trim() : '';
};

const topicId = getArg('--topic');
const mediaId = getArg('--media-id') || null;

if (!topicId) {
  console.error('Usage: node scripts/mark_posted.mjs --topic <id> [--media-id <ig_id>]');
  process.exit(1);
}

const topicsPath = path.resolve('topics.json');
const topics = JSON.parse(fs.readFileSync(topicsPath, 'utf8'));
const idx = topics.findIndex(t => t.id === topicId);

if (idx === -1) {
  console.error(`ERROR: Topic "${topicId}" not found.`);
  process.exit(1);
}

topics[idx].status = 'posted';
topics[idx].postedAt = new Date().toISOString();
topics[idx].igMediaId = mediaId;

fs.writeFileSync(topicsPath, JSON.stringify(topics, null, 2) + '\n', 'utf8');
console.log(`Marked "${topicId}" as posted (mediaId=${mediaId || 'n/a'}).`);

#!/usr/bin/env node
/**
 * Picks the next "ready" topic from topics.json (or a specific --topic <id>).
 * Writes key=value outputs to GITHUB_OUTPUT when running in GitHub Actions.
 */
import fs from 'node:fs';
import path from 'node:path';

const args = process.argv.slice(2);
const topicArgIdx = args.indexOf('--topic');
const requestedId = topicArgIdx !== -1 ? (args[topicArgIdx + 1] || '').trim() : '';

const topicsPath = path.resolve('topics.json');
const topics = JSON.parse(fs.readFileSync(topicsPath, 'utf8'));

let chosen;
if (requestedId) {
  chosen = topics.find(t => t.id === requestedId);
  if (!chosen) {
    console.error(`ERROR: Topic "${requestedId}" not found in topics.json`);
    process.exit(1);
  }
} else {
  chosen = topics.find(t => t.status === 'ready');
  if (!chosen) {
    console.log('No ready topics left in topics.json. Add more topics to continue posting!');
    if (process.env.GITHUB_OUTPUT) {
      fs.appendFileSync(process.env.GITHUB_OUTPUT, 'found=false\n');
    }
    process.exit(0);
  }
}

console.log(`Selected topic: ${chosen.id} (${chosen.title}) | template=${chosen.template} | duration=${chosen.duration}s`);

// Save caption to a temp file so multiline captions & emojis pass cleanly between steps
fs.mkdirSync(path.resolve('out'), { recursive: true });
fs.writeFileSync(path.resolve('out/caption.txt'), chosen.caption || '', 'utf8');
fs.writeFileSync(path.resolve('out/topic.json'), JSON.stringify(chosen, null, 2), 'utf8');

if (process.env.GITHUB_OUTPUT) {
  const out = [
    'found=true',
    `topic_id=${chosen.id}`,
    `title=${chosen.title}`,
    `template=${chosen.template || 'template.html'}`,
    `duration=${chosen.duration || 48}`,
    `video_filename=maldino_tech_${chosen.id}.mp4`,
  ].join('\n') + '\n';
  fs.appendFileSync(process.env.GITHUB_OUTPUT, out);
}

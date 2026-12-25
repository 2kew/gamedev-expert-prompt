// Opened through the relay, this page talks to a real agent. Anywhere else it plays two prepared rounds and says so.
import { onRelay, relay, takes } from '../web/takes.js';
import { prepared } from './rounds.js';
import { G } from './scene.js';

const how = document.getElementById('how');
const touch = matchMedia('(pointer:coarse)').matches;
const words = {
  foot: 'Demo. No agent is connected on this page.',
  useTitle: 'This is what your agent would get.',
  use: 'There is no agent on this page. On your machine it builds exactly these values in.',
  none: 'On your machine, your agent would take Takes out and leave the game alone.',
};
let demo = null;

const landing = (round, next) => {
  if (round.id === 'r1') how.textContent = touch ? 'Now tap > at the top and hit one again.' : `Now press ${next} and hit one again.`;
  else takes.config({ words: { ...words, round: 'Prepared round' } });
};
const turned = live => {
  if (live.take !== 'original') how.remove();
};

how.textContent = touch ? 'Tap a side to swing. Hold to walk.' : 'A D to move.  J or click to swing.';
G.onhit = () => {
  if (G.hits >= 2 && demo) setTimeout(() => demo.start(), 700);
  if (G.hits === 4 && !demo) how.remove();
};
takes.config({
  enabled: true, // also when it is not on localhost
  transport: onRelay().then(yes => {
    if (yes) return relay(location.origin);
    takes.config({ words });
    return link => (demo = prepared(link, landing, turned));
  }),
});

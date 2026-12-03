import React, { useState } from 'react';
import { api } from '../../shared/api';
import type { TopicCandidate } from '../../shared/types';

interface TopicFinderProps {
  onSelectTopic: (candidate: TopicCandidate) => void;
}

const SOURCE_OPTIONS: Array<{ id: string; label: string }> = [
  { id: 'youtube_suggest', label: 'YT検索候補' },
  { id: 'reddit', label: 'Reddit' },
  { id: 'google_news', label: 'News' },
  { id: 'hackernews', label: 'HN' },
  { id: 'rival_outlier', label: 'Outliers' },
];

export const TopicFinder: React.FC<TopicFinderProps> = ({ onSelectTopic }) => {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState('');
  const [subreddit, setSubreddit] = useState('');
  const [lang, setLang] = useState<'ja' | 'en'>('ja');
  const [sources, setSources] = useState<string[]>([
    'youtube_suggest',
    'reddit',
    'google_news',
    'hackernews',
    'rival_outlier',
  ]);
  const [candidates, setCandidates] = useState<TopicCandidate[]>([]);
  const [isSearching, setIsSearching] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const [hasSearched, setHasSearched] = useState(false);

  const toggleSource = (id: string) => {
    setSources((prev) =>
      prev.includes(id) ? (prev.length > 1 ? prev.filter((s) => s !== id) : prev) : [...prev, id],
    );
  };

  const handleDiscover = async () => {
    setIsSearching(true);
    setErr(null);
    setHasSearched(true);
    try {
      const res = await api.discoverTopics({
        query: query.trim(),
        subreddit: subreddit.trim(),
        sources,
        lang,
        limit_per_source: 5,
      });
      setCandidates(res.candidates || []);
    } catch (e: any) {
      setErr(e.data?.error || e.message || 'トピック探索に失敗しました');
    } finally {
      setIsSearching(false);
    }
  };

  return (
    <div className="rounded-[10px] bg-[#0B0F19] border border-[#1E293B] p-3 space-y-2.5">
      <div className="flex items-center justify-between gap-2">
        <div>
          <span className="text-[12px] font-bold text-[#38BDF8]">
            💡 ネタが思いつかない場合 (Topic-Agnostic Finder)
          </span>
          <p className="text-[11px] text-[#64748B]">
            APIキー不要で YouTube検索候補 / Reddit / News / HN / 外れ値動画から切り口を探索します。
          </p>
        </div>
        <button
          type="button"
          onClick={() => setOpen(!open)}
          className="h-[28px] px-3 rounded-[6px] bg-[#1E293B] hover:bg-[#334155] text-[#E2E8F0] text-[11.5px] font-bold shrink-0"
        >
          {open ? '▲ 閉じる' : '🔍 ネタを探す'}
        </button>
      </div>

      {open && (
        <div className="space-y-2.5 pt-2 border-t border-[#1E293B]">
          <div className="flex flex-wrap gap-2">
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter') {
                  e.preventDefault();
                  void handleDiscover();
                }
              }}
              placeholder="キーワード任意 (例: ゲーム開発, Rust, 宇宙, 歴史... 空欄でトレンド取得)"
              className="flex-1 min-w-[200px] bg-[#111827] border border-[#334155] focus:border-[#38BDF8] rounded-[7px] px-2.5 py-1.5 text-[12px] text-[#F8FAFC] focus:outline-none"
            />
            <input
              value={subreddit}
              onChange={(e) => setSubreddit(e.target.value)}
              placeholder="Subreddit任意 (例: gaming)"
              className="w-[155px] bg-[#111827] border border-[#334155] focus:border-[#38BDF8] rounded-[7px] px-2.5 py-1.5 text-[12px] text-[#F8FAFC] focus:outline-none"
            />
            <select
              value={lang}
              onChange={(e) => setLang(e.target.value as 'ja' | 'en')}
              aria-label="探索言語"
              className="w-[72px] bg-[#111827] border border-[#334155] rounded-[7px] px-2 py-1.5 text-[12px] font-bold text-[#F8FAFC]"
            >
              <option value="ja">JP</option>
              <option value="en">EN</option>
            </select>
            <button
              type="button"
              onClick={() => void handleDiscover()}
              disabled={isSearching}
              className="h-[32px] px-3.5 rounded-[7px] bg-gradient-to-br from-[#0284C7] to-[#0369A1] text-white text-[12px] font-extrabold disabled:opacity-50"
            >
              {isSearching ? '⏳ 探索中...' : '🔎 探索'}
            </button>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {SOURCE_OPTIONS.map((src) => {
              const active = sources.includes(src.id);
              return (
                <button
                  key={src.id}
                  type="button"
                  onClick={() => toggleSource(src.id)}
                  className={`px-2 py-0.5 rounded-full text-[10.5px] font-bold border transition-colors ${
                    active
                      ? 'bg-[#0C4A6E]/60 border-[#38BDF8]/50 text-[#BAE6FD]'
                      : 'bg-[#111827] border-[#334155] text-[#64748B]'
                  }`}
                >
                  {active ? '✓ ' : ''}{src.label}
                </button>
              );
            })}
          </div>

          {err && (
            <div className="text-[11.5px] text-rose-300 bg-rose-950/40 border border-rose-800/50 rounded-[6px] px-2.5 py-1.5">
              {err}
            </div>
          )}

          {candidates.length > 0 ? (
            <div className="max-h-64 overflow-y-auto space-y-1.5 pr-1">
              {candidates.map((cand, i) => (
                <div
                  key={`${cand.source}-${i}-${cand.title}`}
                  className="rounded-[8px] bg-[#111827] border border-[#1E293B] hover:border-[#38BDF8]/50 p-2.5 flex items-start justify-between gap-2.5"
                >
                  <div className="min-w-0 flex-1 space-y-0.5">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <span className="px-1.5 py-0.5 rounded bg-[#1E293B] text-[#38BDF8] text-[10px] font-bold uppercase">
                        {cand.source}
                      </span>
                      <span className="px-1.5 py-0.5 rounded bg-[#064E3B]/70 text-[#6EE7B7] text-[10px] font-bold">
                        {cand.suggested_archetype}
                      </span>
                      {cand.signal_label && (
                        <span className="text-[10.5px] text-[#94A3B8]">{cand.signal_label}</span>
                      )}
                    </div>
                    <p className="text-[12px] font-bold text-[#F8FAFC] break-words">{cand.title}</p>
                    {cand.angle_pitch && (
                      <p className="text-[10.5px] text-[#94A3B8] truncate">{cand.angle_pitch}</p>
                    )}
                  </div>
                  <button
                    type="button"
                    onClick={() => {
                      onSelectTopic(cand);
                      setOpen(false);
                    }}
                    className="h-[28px] px-2.5 rounded-[6px] bg-[#065F46] hover:bg-[#059669] text-white text-[11px] font-bold shrink-0"
                  >
                    この企画を採用
                  </button>
                </div>
              ))}
            </div>
          ) : (
            hasSearched && !isSearching && (
              <p className="text-[11px] text-[#64748B]">
                候補が見つかりませんでした。キーワードを変えるか別のソースを有効にしてください。
              </p>
            )
          )}
        </div>
      )}
    </div>
  );
};

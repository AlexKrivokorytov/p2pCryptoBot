import { useState, useEffect, useRef } from "react";
import { Link } from "react-router-dom";
import { Search as SearchIcon, X } from "lucide-react";
import { Star } from "lucide-react";
import type { Product } from "../api/client";
import { marketplaceApi } from "../api/client";
import { tgHapticLight } from "../lib/tg";

function PriceTag({ product }: { product: Product }) {
  if (product.currency_type === "XTR")
    return <span className="flex items-center"><Star className="w-3.5 h-3.5 mr-0.5 fill-yellow-400 stroke-yellow-500" />{product.price}</span>;
  if (product.currency_type === "FIAT") return <span>${product.price}</span>;
  return <span>{product.price} {product.crypto_asset}</span>;
}

export function SearchPage() {
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Product[]>([]);
  const [loading, setLoading] = useState(false);
  const [searched, setSearched] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const debounceRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const updateQuery = (value: string) => {
    setQuery(value);
    if (!value.trim()) {
      if (debounceRef.current) clearTimeout(debounceRef.current);
      setResults([]);
      setSearched(false);
    }
  };

  useEffect(() => {
    inputRef.current?.focus();
  }, []);

  useEffect(() => {
    if (!query.trim()) return;
    if (debounceRef.current) clearTimeout(debounceRef.current);
    debounceRef.current = setTimeout(async () => {
      setLoading(true);
      try {
        const data = await marketplaceApi.getProducts({ q: query });
        setResults(data);
      } catch {
        setResults([]);
      } finally {
        setLoading(false);
        setSearched(true);
      }
    }, 400);
  }, [query]);

  return (
    <div className="flex flex-col h-full" style={{ background: "var(--tg-theme-bg-color, #fff)" }}>
      {/* Search bar */}
      <div className="p-4">
        <div
          className="flex items-center gap-2 px-3 rounded-xl"
          style={{ background: "var(--tg-theme-secondary-bg-color, #f0f0f0)", height: "44px" }}
        >
          <SearchIcon className="w-4 h-4 shrink-0" style={{ color: "var(--tg-theme-hint-color, #999)" }} />
          <input
            ref={inputRef}
            value={query}
            onChange={(e) => updateQuery(e.target.value)}
            placeholder="Search products..."
            className="flex-1 bg-transparent outline-none text-sm"
            style={{ color: "var(--tg-theme-text-color, #000)" }}
          />
          {query && (
            <button onClick={() => updateQuery("")} className="shrink-0">
              <X className="w-4 h-4" style={{ color: "var(--tg-theme-hint-color, #999)" }} />
            </button>
          )}
        </div>
      </div>

      {/* Results */}
      <div className="flex-1 overflow-y-auto px-4 pb-4">
        {!query && (
          <div className="flex flex-col items-center justify-center py-16 opacity-40">
            <span className="text-5xl mb-3">🔍</span>
            <p className="text-sm">Type to search products</p>
          </div>
        )}

        {loading && (
          <div className="space-y-3">
            {[1, 2, 3].map((i) => (
              <div key={i} className="flex gap-3 animate-pulse">
                <div className="w-16 h-16 rounded-xl shrink-0" style={{ background: "var(--tg-theme-secondary-bg-color, #f0f0f0)" }} />
                <div className="flex-1 py-1 space-y-2">
                  <div className="h-3 rounded" style={{ background: "var(--tg-theme-secondary-bg-color, #f0f0f0)", width: "70%" }} />
                  <div className="h-3 rounded" style={{ background: "var(--tg-theme-secondary-bg-color, #f0f0f0)", width: "40%" }} />
                </div>
              </div>
            ))}
          </div>
        )}

        {!loading && searched && results.length === 0 && (
          <div className="flex flex-col items-center justify-center py-16 opacity-40">
            <span className="text-5xl mb-3">😔</span>
            <p className="text-sm">Nothing found for "{query}"</p>
          </div>
        )}

        {!loading && results.length > 0 && (
          <div className="space-y-2">
            {results.map((product) => (
              <Link
                key={product.id}
                to={`/product/${product.id}`}
                onClick={tgHapticLight}
                className="flex gap-3 p-3 rounded-2xl active:scale-[0.98] transition-transform"
                style={{
                  textDecoration: "none",
                  color: "var(--tg-theme-text-color, #000)",
                  background: "var(--tg-theme-secondary-bg-color, #f0f0f0)",
                }}
              >
                <div
                  className="w-16 h-16 rounded-xl shrink-0 flex items-center justify-center text-2xl"
                  style={{ background: "var(--tg-theme-bg-color, #fff)" }}
                >
                  {product.currency_type === "XTR" ? "⭐" : product.currency_type === "CRYPTO" ? "💎" : "🛍️"}
                </div>
                <div className="flex-1 min-w-0">
                  <p className="font-semibold text-sm leading-tight mb-1 truncate">{product.title}</p>
                  <p className="text-xs mb-2 line-clamp-1" style={{ color: "var(--tg-theme-hint-color, #999)" }}>
                    {product.description}
                  </p>
                  <p className="font-bold text-sm flex items-center" style={{ color: "var(--tg-theme-button-color, #5288c1)" }}>
                    <PriceTag product={product} />
                  </p>
                </div>
              </Link>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

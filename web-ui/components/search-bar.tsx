'use client'

import { useRef, type ReactNode } from 'react'
import { Input } from '@/components/ui/input'
import { Search } from 'lucide-react'

interface SearchBarProps {
  value: string
  onChange: (value: string) => void
  placeholder?: string
  action?: ReactNode
}

export function SearchBar({ value, onChange, placeholder = 'Search subagents...', action }: SearchBarProps) {
  const inputRef = useRef<HTMLInputElement>(null)
  return (
    <div className="relative">
      <Search className="absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
      <Input
        ref={inputRef}
        type="search"
        maxLength={500}
        aria-label={placeholder}
        placeholder={placeholder}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className={action ? "pl-10 pr-28 [&::-webkit-search-cancel-button]:hidden" : "pl-10"}
      />
      {action && <div className="absolute right-2 top-1/2 -translate-y-1/2" onClick={() => inputRef.current?.focus()}>{action}</div>}
    </div>
  )
}
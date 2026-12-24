// The page engine's files by path, which vite.config.ts packs as the page builds
declare module 'virtual:engine' {
  const files: Record<string, string>
  export default files
}

// The layout and first frame the page shows while that engine loads (bake.ts)
declare module 'virtual:opening' {
  const opening: {
    layout: string
    frame: string
  }
  export default opening
}

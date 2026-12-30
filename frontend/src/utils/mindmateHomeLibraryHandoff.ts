/** Hide the home-library handoff block that Dify stores with a generated diagram. */

const HOME_SAVE_BLOCK_RE = /\n*MG_HOME_SAVE:[A-Za-z0-9+/=]+\nMG_HOME_SAVE_END\n*/g
const HOME_SAVE_DANGLING_RE = /\n*MG_HOME_SAVE:[\s\S]*$/

/** Drop a complete or still-streaming ``MG_HOME_SAVE`` payload from visible markdown. */
export function stripHomeLibraryHandoff(content: string): string {
  return (content || '')
    .replace(HOME_SAVE_BLOCK_RE, '\n')
    .replace(HOME_SAVE_DANGLING_RE, '')
    .replace(/\n{3,}/g, '\n\n')
    .trim()
}

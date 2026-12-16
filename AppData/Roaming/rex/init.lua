-- Rex server configuration.
-- Docs: https://www.superlogical.com/rex/docs/customize/config
-- After a change, run `rex config check`, then `rex config reload`.
-- The look of the Windows app (theme, fonts) is not set here. See
-- AppData/Local/Superlogical/Rex/modify_config.ini in the chezmoi source.

-- Tells what the pane runs. Returns false when it is not Neovim. For Neovim,
-- returns the letters, out of "hjkl", of the directions in which Neovim has
-- no more windows.
-- Neovim reports this in the pane title, for example "nvim a.txt [hl]"
-- (nvim: lua/fcybis/lazy/smart-splits.lua). The title also shows Neovim that
-- hides behind another program, such as wsl.exe or `chezmoi cd`.
-- ponytail: Neovim over a plain `ssh` does not set that title, because
-- REX_BLOCK does not reach the remote machine. Use a Rex host for that.
local function vim_edges(ctx)
  local args = { block_id = ctx.block_id }
  local title = (rex.block.call('com.superlogical.terminal', 'title', args) or {}).title or ''
  if title:match('^nvim') then
    return title:match('%[([hjkl]*)%]$') or ''
  end
  -- Neovim without the title: let it have every key.
  local proc = rex.block.call('com.superlogical.terminal', 'process', args)
  return ((proc and proc.foreground or {}).name or ''):match('^n?vim') and '' or false
end

-- Leader key, with the same letters as the wezterm config
-- (dot_config/wezterm/config/bindings.lua). Press Ctrl+Space, release it, then
-- press the key. Esc cancels. Rex has no time limit between the two keys.
for key, action in pairs({
  v = { 'pane.split', { direction = 'down' } }, -- wezterm SplitVertical: new pane below
  s = { 'pane.split', { direction = 'right' } }, -- wezterm SplitHorizontal: new pane on the right
  q = { 'pane.close' },
  [','] = { 'client.tab.rename' },
  f = { 'pane.go_to' }, -- wezterm: tab navigator. The app default is Ctrl+P, freed below.
  space = { 'session.switch' }, -- wezterm: workspace list. A Rex session is the nearest thing.
  w = { 'session.rename' }, -- wezterm: rename workspace
  ['/'] = { 'client.find.open' }, -- the app default is Ctrl+F, which zooms below
}) do
  rex.bind('ctrl+space>' .. key, action[1], action[2])
end

-- Ctrl+F zooms the pane, like in wezterm, and no longer opens find, which is
-- the app default for the key. Ctrl+Shift+Enter still zooms too.
rex.unbind('ctrl+f', 'client.find.open')
rex.bind('ctrl+f', 'pane.zoom')

-- App defaults that Neovim needs. Without a binding the key goes to the program.
-- `rex keymap` warns that nothing is bound to these keys, because it does not
-- load the app's default bindings. The warning is harmless.
rex.unbind('ctrl+d') -- app: split pane. Neovim: half a page down.
rex.unbind('ctrl+n') -- app: new window. Neovim: next completion.
rex.unbind('ctrl+p') -- app: go to anything. Neovim: previous completion.

-- Left and right change tab when there is no pane that way. The app keeps the
-- shown tab on its own side, so this must be an action of the app. A call
-- such as rex.session.focus_next_window does not change the tab on screen.
local tab_action = { left = 'client.tab.previous', right = 'client.tab.next' }

-- Alt+h/j/k/l moves focus between Neovim windows, then panes, then tabs, like
-- the wezterm bindings.
-- Each key runs a custom action and not a plain Lua function, because only an
-- action can give work back to the app with rex.client.queue. The app accepts
-- that without the "Remote Control" setting.
for key, direction in pairs({ h = 'left', j = 'down', k = 'up', l = 'right' }) do
  rex.action({
    name = 'navigate_' .. direction,
    title = 'Navigate ' .. direction .. ' (Neovim window, pane, tab)',
    run = function(ctx)
      local edges = vim_edges(ctx)
      if edges and not edges:find(key, 1, true) then
        -- Neovim has a window in that direction, so it gets the key, and
        -- smart-splits.nvim moves there.
        rex.client.queue('pane.send_key', { key = 'alt+' .. key })
        return
      end
      -- Start from the pane that got the key. The session can point at another
      -- tab than the one on screen.
      local before = rex.session.focus_block({ block_id = ctx.block_id })
      local after = rex.session.focus_direction({ direction = direction })
      -- The revision changes only when focus moved. Same revision: no pane there.
      if tab_action[direction] and before and after and before.revision == after.revision then
        rex.client.queue(tab_action[direction])
      end
    end,
  })
  rex.bind('alt+' .. key, 'navigate_' .. direction)
end

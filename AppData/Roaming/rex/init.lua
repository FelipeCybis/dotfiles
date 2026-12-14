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

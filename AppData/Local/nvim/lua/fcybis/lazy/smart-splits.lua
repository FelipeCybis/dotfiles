-- Alt+h/j/k/l moves across Neovim windows and terminal panes as one grid.
-- Order: Neovim window, then Neovim tabpage (left and right), then the
-- terminal's pane, then the terminal's tab.
-- In Rex, Neovim reports in the pane title where it has no more windows, and
-- the Rex config then moves the pane or the tab itself, without a call from
-- Neovim (chezmoi: AppData/Roaming/rex/init.lua).

-- In a WSL pane of the Windows Rex app, the Linux `rex` talks to another
-- server. The Windows rex.exe owns the pane. Rex names REX_BLOCK in WSLENV for
-- the panes it starts, so that is the sign to call rex.exe.
-- The backend calls it only when the title was not up to date yet.
local rex_bin = (vim.env.WSLENV or ''):find('REX_BLOCK', 1, true) and 'rex.exe' or 'rex'

local wezterm_keys = { left = 'h', down = 'j', up = 'k', right = 'l' }

-- Runs when there is no Neovim window and no Rex pane in that direction.
local function at_edge(ctx)
  -- Left/right: go to the neighbor Neovim tabpage, if there is one.
  local step = ({ left = -1, right = 1 })[ctx.direction]
  local tab = step and vim.api.nvim_list_tabpages()[vim.fn.tabpagenr() + step]
  if tab then
    vim.api.nvim_set_current_tabpage(tab)
  elseif not ctx.backend then
    -- Not in Rex, so hand off to WezTerm, which moves the pane or the tab.
    -- dot_config/wezterm/config/neovim.lua listens for this user var.
    require('wezterm').set_user_var('WEZTERM_MOVE', wezterm_keys[ctx.direction])
  end
end

-- A titlestring item that gives the letter `key` when Neovim has no window in
-- that direction (and `extra`, a Vim expression, holds).
local function edge(key, extra)
  return ("%%{winnr()==winnr('%s')%s?'%s':''}"):format(key, extra or '', key)
end

local keys = {}
for key, direction in pairs({ h = 'left', j = 'down', k = 'up', l = 'right' }) do
  table.insert(keys, {
    '<A-' .. key .. '>',
    function() require('smart-splits')['move_cursor_' .. direction]() end,
    desc = 'Move to the ' .. direction .. ' window or pane',
  })
end

return {
  'smart-splits-nvim/smart-splits.nvim',
  version = '^3.0.0',
  dependencies = {
    'willothy/wezterm.nvim',
    { 'rawnly/smart-splits-backend-rex', opts = { bin = rex_bin } },
  },
  init = function()
    if vim.env.REX_BLOCK then
      -- The pane title tells the Rex config that this is Neovim, also behind
      -- wsl.exe or `chezmoi cd`, and where Neovim has no more windows, for
      -- example "nvim a.txt [hl]". For h and l, a neighbor tabpage counts as
      -- one more window, so the key still comes to Neovim.
      vim.o.title = true
      vim.o.titlelen = 0 -- No cut: the Rex config needs both ends of the title.
      vim.o.titlestring = 'nvim %t ['
        .. edge('h', '&&tabpagenr()==1')
        .. edge('j')
        .. edge('k')
        .. edge('l', "&&tabpagenr()==tabpagenr('$')")
        .. ']'
      -- Rex keeps the title after Neovim quits, so clear it on the way out.
      vim.api.nvim_create_autocmd('VimLeave', {
        callback = function() vim.api.nvim_chan_send(vim.v.stderr, '\027]2;\007') end,
      })
    end
  end,
  opts = {
    mux = {
      backend = 'smart-splits-backend-rex',
      -- Rex is absent when Neovim runs in WezTerm, and that is expected.
      warn_if_unusable = false,
    },
    move = { at_edge = at_edge },
  },
  keys = keys,
}

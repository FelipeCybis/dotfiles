return {
  "willothy/wezterm.nvim",
  config = function()
    local wezterm = require("wezterm")
    -- Set/remove a user variable so Wezterm knows we are in nvim
    wezterm.set_user_var("NVIM_WEZTERM", true)
    vim.api.nvim_create_autocmd("ExitPre", {
      callback = function() wezterm.set_user_var("NVIM_WEZTERM", false) end, -- the function to call
    })
    -- The <A-hjkl> mappings live in smart-splits.lua. At the edge they set the
    -- WEZTERM_MOVE user var, which the wezterm config handles.
  end,
}

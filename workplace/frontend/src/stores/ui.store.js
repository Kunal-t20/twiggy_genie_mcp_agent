import { create } from 'zustand'
export const useUiStore = create(() => ({
  navCollapsed: false,
  drawer: null,
  cartBusy: false,
}))

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { createVuetify } from 'vuetify'

const vuetify = createVuetify()
const register = vi.fn(async () => ({}))
const login = vi.fn(async () => ({}))
const push = vi.fn()

vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { slug: 'demo' } }),
  useRouter: () => ({ push }),
}))

vi.mock('@/stores/customer.store', () => ({
  useCustomerStore: () => ({ register, login }),
}))

import CustomerAuthView from '@/views/CustomerAuthView.vue'

async function openRegisterTab() {
  const wrapper = mount(CustomerAuthView, {
    global: { plugins: [createPinia(), vuetify] },
  })
  const tab = wrapper.findAll('button').find((b) => b.text().includes('Registrarme'))
  await tab?.trigger('click')
  await flushPromises()
  return wrapper
}

// The login form stays mounted, so scope every lookup to the register form (last one).
function registerForm(wrapper: Awaited<ReturnType<typeof openRegisterTab>>) {
  const forms = wrapper.findAll('form')
  return forms[forms.length - 1]
}

// jsdom does not fire `submit` from a submit-button click, so trigger it on the form.
async function submitRegister(wrapper: Awaited<ReturnType<typeof openRegisterTab>>) {
  await registerForm(wrapper).trigger('submit')
  await flushPromises()
}

describe('CustomerAuthView register', () => {
  beforeEach(() => {
    vi.clearAllMocks()
  })

  it('asks for city and postal code and sends them with the registration payload', async () => {
    const wrapper = await openRegisterTab()
    const form = registerForm(wrapper)

    // Vuetify renders the same label text twice (field + legend), so join first.
    const labels = form
      .findAll('label')
      .map((l) => l.text())
      .join(' | ')
    expect(labels).toContain('Ciudad *')
    expect(labels).toContain('Código postal')

    const inputs = form.findAll('input')
    await inputs[0].setValue('Ana Pérez') // name
    await inputs[1].setValue('ana@example.com') // email
    await inputs[2].setValue('3424508000') // phone
    await inputs[3].setValue('San Martín 1234') // address
    await inputs[4].setValue('Rosario') // city
    await inputs[5].setValue('2000') // postal code
    await inputs[6].setValue('Pass123!') // password

    await submitRegister(wrapper)

    expect(register).toHaveBeenCalledWith(
      'demo',
      expect.objectContaining({
        address: 'San Martín 1234',
        city: 'Rosario',
        postal_code: '2000',
      }),
    )
  })

  it('requires the city before submitting', async () => {
    const wrapper = await openRegisterTab()
    const inputs = registerForm(wrapper).findAll('input')
    await inputs[0].setValue('Ana Pérez')
    await inputs[1].setValue('ana@example.com')
    await inputs[2].setValue('3424508000')
    await inputs[3].setValue('San Martín 1234')
    await inputs[6].setValue('Pass123!')

    await submitRegister(wrapper)

    expect(register).not.toHaveBeenCalled()
    expect(registerForm(wrapper).text()).toContain('Requerido')
  })
})

import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { DataTable } from '../components/DataTable'
import { Delta, EmptyState, Modal } from '../components/ui'

describe('Delta', () => {
  it('encodes direction with an icon and sign, not colour alone', () => {
    const { container } = render(<Delta value={12.34} label="MoM" />)
    expect(screen.getByText(/\+12\.3%/)).toBeInTheDocument()
    expect(container.querySelector('svg')).not.toBeNull()
  })
  it('shows n/a when no comparison is available', () => {
    render(<Delta value={null} label="YoY" />)
    expect(screen.getByText('YoY: n/a')).toBeInTheDocument()
  })
})

describe('DataTable', () => {
  it('renders columns, rows and formatted cells', () => {
    render(<DataTable columns={['Region', 'Sales']} rows={[{ Region: 'North', Sales: 1234.5 }, { Region: null, Sales: null }]} />)
    expect(screen.getByText('Region')).toBeInTheDocument()
    expect(screen.getByText('North')).toBeInTheDocument()
    expect(screen.getAllByRole('row')).toHaveLength(3)
  })
  it('shows an empty message', () => {
    render(<DataTable columns={['a']} rows={[]} empty="Nothing here" />)
    expect(screen.getByText('Nothing here')).toBeInTheDocument()
  })
})

describe('Modal', () => {
  it('closes on Escape and is labelled for assistive tech', () => {
    const onClose = vi.fn()
    render(<Modal open onClose={onClose} title="New dashboard"><p>body</p></Modal>)
    expect(screen.getByRole('dialog', { name: 'New dashboard' })).toBeInTheDocument()
    fireEvent.keyDown(window, { key: 'Escape' })
    expect(onClose).toHaveBeenCalled()
  })
  it('renders nothing when closed', () => {
    render(<Modal open={false} onClose={() => {}} title="x"><p>hidden</p></Modal>)
    expect(screen.queryByText('hidden')).toBeNull()
  })
})

describe('EmptyState', () => {
  it('renders title and action', () => {
    render(<EmptyState title="No data" action={<button>Upload</button>} />)
    expect(screen.getByRole('button', { name: 'Upload' })).toBeInTheDocument()
  })
})

import { useEffect, useRef, type RefObject } from 'react'
import * as THREE from 'three'
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js'
import type { Layout } from './frame'

// A light's glow across, in PointsMaterial's units (half the view's height, 1 away; the tree is 1 high)
const SIZE = 0.06
// How far the camera starts from the trunk
const DISTANCE = 1.9
// One full turn round the tree every 80 seconds
const TURN_SPEED = 0.75

/** A soft round spot, bright in the middle, for each light. */
function glow(): THREE.Texture {
  const canvas = document.createElement('canvas')
  canvas.width = canvas.height = 64
  const context = canvas.getContext('2d')!
  const gradient = context.createRadialGradient(32, 32, 0, 32, 32, 32)
  gradient.addColorStop(0, 'rgba(255,255,255,1)')
  gradient.addColorStop(0.2, 'rgba(255,255,255,0.8)')
  gradient.addColorStop(0.5, 'rgba(255,255,255,0.15)')
  gradient.addColorStop(1, 'rgba(255,255,255,0)')
  context.fillStyle = gradient
  context.fillRect(0, 0, 64, 64)
  return new THREE.CanvasTexture(canvas)
}

function points(positions: Float32Array, colors: Float32Array, material: THREE.PointsMaterial): THREE.Points {
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3))
  geometry.setAttribute('color', new THREE.BufferAttribute(colors, 3))
  return new THREE.Points(geometry, material)
}

/** The lights round the cone in 3D, lit as the last frame has them, filling its parent. */
export default function Tree({ layout, colors }: { layout: Layout; colors: RefObject<Float32Array> }) {
  const host = useRef<HTMLDivElement>(null)

  useEffect(() => {
    const renderer = new THREE.WebGLRenderer({ antialias: true })
    renderer.setPixelRatio(window.devicePixelRatio)
    host.current!.appendChild(renderer.domElement)

    const map = glow()
    // the tree is 1 high, its trunk on the y axis
    const tree = new THREE.Scene()
    const treeColors = colors.current
    const treeMaterial = new THREE.PointsMaterial({
      size: SIZE,
      map,
      vertexColors: true,
      blending: THREE.AdditiveBlending,
      transparent: true,
      depthWrite: false,
    })
    const cloud = points(new Float32Array(layout.flatMap((l) => [l.x, l.y, l.z])), treeColors, treeMaterial)
    tree.add(cloud)
    const camera = new THREE.PerspectiveCamera(40, 1, 0.01, 100)
    camera.position.set(0, 0.7, DISTANCE)
    const controls = new OrbitControls(camera, renderer.domElement)
    controls.target.set(0, 0.45, 0)
    controls.enablePan = false
    controls.enableDamping = true
    controls.autoRotate = true
    controls.autoRotateSpeed = TURN_SPEED
    controls.minDistance = 0.5
    controls.maxDistance = 6
    controls.update()

    const resize = () => {
      const width = host.current!.clientWidth
      const height = host.current!.clientHeight
      if (!width || !height) return
      renderer.setSize(width, height)
      camera.aspect = width / height
      // the lens wide enough for the whole tree, its height on a wide screen and its base on a phone
      const half = Math.max(0.6, 0.5 / camera.aspect)
      camera.fov = (2 * Math.atan(half / DISTANCE) * 180) / Math.PI
      camera.updateProjectionMatrix()
    }
    resize()
    const observer = new ResizeObserver(resize)
    observer.observe(host.current!)

    const timer = new THREE.Timer()
    renderer.setAnimationLoop((time) => {
      timer.update(time)
      cloud.geometry.attributes.color.needsUpdate = true
      controls.update(timer.getDelta())
      renderer.render(tree, camera)
    })

    return () => {
      renderer.setAnimationLoop(null)
      observer.disconnect()
      controls.dispose()
      cloud.geometry.dispose()
      treeMaterial.dispose()
      map.dispose()
      renderer.dispose()
      renderer.domElement.remove()
    }
  }, [layout, colors])

  return <div className="tree3d" ref={host} />
}

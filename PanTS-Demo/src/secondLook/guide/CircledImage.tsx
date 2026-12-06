import { useState } from "react";
import { type Circle, imageSrc, usableCircle } from "../api";
import "./guide.css";

// A picture with an optional circle drawn over it as SVG: the spot where a planted mistake is. The circle's numbers are
// fractions of the picture's width (SPEC section 9), so the drawing area is one unit wide and as tall as the picture's
// shape, which keeps the circle round on any picture.

export default function CircledImage({ src, alt, circle, caption, lazy = true }: {
	src: string;
	alt: string;
	circle?: Partial<Circle> | null;
	caption?: string;
	lazy?: boolean;
}) {
	const [aspect, setAspect] = useState(1);
	const ring = usableCircle(circle);
	return (
		<figure className="sl-fig">
			<span className="sl-fig-frame">
				<img
					src={imageSrc(src)}
					alt={alt}
					loading={lazy ? "lazy" : undefined}
					draggable={false}
					onLoad={(e) => {
						const img = e.currentTarget;
						if (img.naturalWidth > 0 && img.naturalHeight > 0) setAspect(img.naturalHeight / img.naturalWidth);
					}}
				/>
				{ring && (
					<svg className="sl-ring" viewBox={`0 0 1 ${aspect}`} preserveAspectRatio="none" aria-hidden="true" data-testid="mistake-circle">
						<circle cx={ring.x} cy={ring.y} r={ring.r} className="sl-ring-halo" vectorEffect="non-scaling-stroke" />
						<circle cx={ring.x} cy={ring.y} r={ring.r} className="sl-ring-line" vectorEffect="non-scaling-stroke" />
					</svg>
				)}
			</span>
			{caption && <figcaption>{caption}</figcaption>}
		</figure>
	);
}

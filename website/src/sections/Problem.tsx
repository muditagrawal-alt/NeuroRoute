import ScrollReveal from "../components/reactbits/ScrollReveal";
import { Container } from "../components/ui";

/** The problem, read at the visitor's own pace: each word comes into focus as they scroll. */
export default function Problem() {
  return (
    <section aria-label="The problem" className="relative pb-16 pt-24 md:pb-20 md:pt-32">
      <Container>
        <div className="max-w-5xl">
          <ScrollReveal
            baseOpacity={0.1}
            enableBlur
            blurStrength={6}
            baseRotation={0}
            textClassName="!text-[clamp(1.7rem,3.4vw,3.1rem)] !leading-[1.22] tracking-tight"
          >
            Most AI products send every request down the same pipeline. A greeting gets a frontier model. A question
            about your refund policy gets a bigger model instead of your documents. A maths answer ships without anyone
            checking the arithmetic. You pay for every step, and nobody checks the result.
          </ScrollReveal>
        </div>
      </Container>
    </section>
  );
}

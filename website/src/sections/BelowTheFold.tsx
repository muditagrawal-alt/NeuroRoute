import Checks from "./Checks";
import { Closing, Footer } from "./Closing";
import Compare from "./Compare";
import Evidence from "./Evidence";
import HowItWorks from "./HowItWorks";
import Problem from "./Problem";
import Results from "./Results";
import RunAnywhere from "./RunAnywhere";
import Safety from "./Safety";

/** Everything after the hero, loaded as its own chunk so the first screen paints sooner. */
export default function BelowTheFold() {
  return (
    <>
      <Problem />
      <Evidence />
      <HowItWorks />
      <Checks />
      <Results />
      <Safety />
      <Compare />
      <RunAnywhere />
      <Closing />
      <Footer />
    </>
  );
}
